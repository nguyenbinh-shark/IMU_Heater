"""Read-only source retrieval; all artifacts stay beside this script."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import hashlib
import json
import requests
import fitz

ROOT = Path(__file__).parent / "literature"
SOURCES = {
    "bmi088.pdf": "https://www.bosch-sensortec.com/media/boschsensortec/downloads/datasheets/bst-bmi088-ds001.pdf",
    "tdkpcb.pdf": "https://invensense.tdk.com/wp-content/uploads/2023/05/an-000393_imu-pcb-design-and-mems-assembly-guidelines.pdf",
    "tipcb.pdf": "https://www.ti.com/lit/an/snoa967a/snoa967a.pdf",
    "djitypec.pdf": "https://rm-static.djicdn.com/tem/35228/RoboMaster%20Development%20Board%20Type%20C%20User%20Manual.pdf",
    "djicode.c": "https://raw.githubusercontent.com/RoboMaster/Development-Board-C-Examples/master/20.standard_robot/application/INS_task.c",
    "px4heater.cpp": "https://raw.githubusercontent.com/PX4/PX4-Autopilot/main/src/drivers/heater/heater.cpp",
    "taprootheater.html": "https://aruw.gitlab.io/controls/taproot/api/classtap_1_1communication_1_1sensors_1_1imu__heater_1_1_imu_heater.html",
    "duylan2010.pdf": "https://vjs.ac.vn/jst/article/download/1132/pdf(Vietnamese)",
    "tello2023.pdf": "https://revistas.unicomfacauca.edu.co/ojs/index.php/itc/article/download/396/322",
}

def fetch(item):
    name, url = item
    result = {"name": name, "url": url, "accessed": "2026-10-23"}
    try:
        response = requests.get(url, timeout=45)
        result.update(status=response.status_code, bytes=len(response.content), content_type=response.headers.get("content-type"))
        if response.ok:
            (ROOT / name).write_bytes(response.content)
            result["sha256"] = hashlib.sha256(response.content).hexdigest()
            if response.content.startswith(b"%PDF"):
                doc = fitz.open(stream=response.content, filetype="pdf")
                content = "\n".join(page.get_text() for page in doc)
                (ROOT / (name + ".txt")).write_text(content, encoding="utf-8")
                result["pages"] = len(doc)
                print(name, content[:600])
    except Exception as error:
        result["error"] = str(error)
    return result

if __name__ == "__main__":
    ROOT.mkdir(parents=True, exist_ok=True)
    results = list(ThreadPoolExecutor().map(fetch, SOURCES.items()))
    (ROOT / "retrieval_manifest.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))
