import subprocess
import time

CLI = r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe"

print("Waiting for STM32 target connection (press RESET on board or toggle board power)...", flush=True)
for i in range(30):
    res = subprocess.run([CLI, "-c", "port=SWD", "freq=1000", "mode=NORMAL"], capture_output=True, text=True)
    if "Device ID" in res.stdout or "Cortex-M7" in res.stdout:
        print("SUCCESS: Target connected!", flush=True)
        print(res.stdout, flush=True)
        break
    time.sleep(1)
else:
    print("Timeout waiting for target.", flush=True)

