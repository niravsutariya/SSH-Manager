"""Expose test failures as GitHub annotations, including for public read-only CI viewers."""
from pathlib import Path
import xml.etree.ElementTree as ET

path = Path('test-results.xml')
if path.exists():
    for case in ET.parse(path).iter('testcase'):
        for failure in list(case.findall('failure')) + list(case.findall('error')):
            text = f"{case.get('classname')}.{case.get('name')}: {failure.text or failure.get('message', '')}"
            escaped = text.replace('%', '%25').replace('\r', '%0D').replace('\n', '%0A')
            print(f'::error::{escaped}')
