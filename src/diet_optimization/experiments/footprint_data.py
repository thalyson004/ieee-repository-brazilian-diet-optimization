"""Read the reference POF environmental-footprint workbook."""

from __future__ import annotations

import hashlib
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from io import BytesIO
from pathlib import Path
from typing import Any



PROJECT_ROOT = Path(__file__).resolve().parents[3]
SOURCE_URL = "https://osf.io/download/fv3tx/"
SOURCE_FILE_ID = "655f914c79d42805e93e8434"
SOURCE_SHA256 = "988040f8e9c668d823c41b0839132a3494b9a3ad6e5a4945e18757542b16d4af"
SOURCE_TITLE = (
    "Atualização das tabelas das pegadas ambientais de alimentos e preparações "
    "culinárias consumidos no Brasil conforme a POF de 2018"
)
METRICS = (
    ("carbon_footprint", 0, "gCO2e per 100 g"),
    ("water_footprint", 1, "liters per 100 g"),
    ("ecological_footprint", 2, "g-m2 per 100 g"),
)
NS = {
    "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "p": "http://schemas.openxmlformats.org/package/2006/relationships",
}


def fetch_pinned_workbook() -> bytes:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={"User-Agent": "brazilian-diet-optimization/0.3"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        content = response.read()
    digest = hashlib.sha256(content).hexdigest()
    if digest != SOURCE_SHA256:
        raise ValueError(
            "Downloaded OSF workbook SHA-256 does not match the pinned source: "
            f"expected {SOURCE_SHA256}, got {digest}"
        )
    return content


def _cell_value(cell: ET.Element, shared_strings: list[str]) -> str | None:
    value = cell.find("m:v", NS)
    if value is None or value.text is None:
        return None
    if cell.attrib.get("t") == "s":
        return shared_strings[int(value.text)]
    return value.text


def parse_official_preparation_sheet(workbook_bytes: bytes) -> dict[str, list[tuple[float, float, float]]]:
    """Read prep labels and CF/WF/EF cells from the source's 100-g worksheet."""
    with zipfile.ZipFile(BytesIO(workbook_bytes)) as workbook:
        workbook_xml = ET.fromstring(workbook.read("xl/workbook.xml"))
        rels_xml = ET.fromstring(workbook.read("xl/_rels/workbook.xml.rels"))
        relations = {
            item.attrib["Id"]: item.attrib["Target"]
            for item in rels_xml.findall("p:Relationship", NS)
        }
        sheet_target = None
        for sheet in workbook_xml.findall(".//m:sheet", NS):
            if sheet.attrib.get("name") == "Tab_Preparacoes_100g_2018":
                sheet_target = relations[sheet.attrib[f"{{{NS['r']}}}id"]]
                break
        if sheet_target is None:
            raise ValueError("Pinned workbook lacks Tab_Preparacoes_100g_2018")
        sheet_path = sheet_target.lstrip("/")
        if not sheet_path.startswith("xl/"):
            sheet_path = f"xl/{sheet_path}"
        shared_root = ET.fromstring(workbook.read("xl/sharedStrings.xml"))
        shared = [
            "".join(text.text or "" for text in item.findall(".//m:t", NS))
            for item in shared_root.findall("m:si", NS)
        ]
        sheet_xml = ET.fromstring(workbook.read(sheet_path))
        values_by_name: defaultdict[str, list[tuple[float, float, float]]] = defaultdict(list)
        for row in sheet_xml.findall(".//m:sheetData/m:row", NS):
            cells = {
                "".join(char for char in cell.attrib["r"] if char.isalpha()): _cell_value(cell, shared)
                for cell in row.findall("m:c", NS)
            }
            name = cells.get("D")
            if not name:
                continue
            try:
                footprints = tuple(float(cells[column]) for column in ("E", "F", "G"))
            except (KeyError, TypeError, ValueError):
                continue
            values_by_name[name].append(footprints)  # type: ignore[arg-type]
        return dict(values_by_name)
