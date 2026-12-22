"""Personal-account watchdog. Never prompt or log messages in a background job."""
import asyncio
import ctypes
import sys
from ctypes import wintypes

import win32api
import win32event

import agent

ROOT = agent.ROOT
STATUS = ROOT / "status.txt"
PAUSE = ROOT / "paused"


def status(value):
    if not STATUS.exists() or STATUS.read_text() != value:
        STATUS.write_text(value)


def keep_awake(enabled):
    power = (ctypes.c_ubyte * 12)()
    plugged = ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)) and power[0] == 1
    flags = 0x80000000 | int(bool(enabled and plugged))
    fn = ctypes.windll.kernel32.SetThreadExecutionState
    fn.argtypes = [wintypes.DWORD]
    fn.restype = wintypes.DWORD
    return bool(fn(flags))


async def watch(delay=5):
    retry = 5
    while True:
        if PAUSE.exists() or not (agent.VAULT.exists() and (ROOT / "deepseek.bin").exists()):
            status("Pauza" if PAUSE.exists() else "Kalitlar va Telegram sessiyasi kutilmoqda")
            await asyncio.sleep(delay)
            continue
        mutex = win32event.CreateMutex(None, False, "Local\\TelegramAgentUZ")
        if win32api.GetLastError() == 183:
            mutex.Close()
            status("Boshqa agent oynasi ochiq")
            await asyncio.sleep(delay)
            continue
        try:
            status("Ulanmoqda")
            task = asyncio.create_task(agent.main(background=True, on_ready=lambda: status("Faol")))
            while not task.done():
                keep_awake(True)
                await asyncio.wait([task], timeout=delay)
                if PAUSE.exists():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                    break
            else:
                await task
            retry = 5
        except PermissionError:
            PAUSE.touch()
            status("Telegramga qayta kiring")
        except Exception as exc:
            status("Qayta ulanish: " + type(exc).__name__)
            retry = min(120, retry * 2)
        finally:
            keep_awake(False)
            mutex.Close()
        if not PAUSE.exists():
            status("Qayta ulanmoqda")
            for _ in range(retry):
                if PAUSE.exists():
                    break
                await asyncio.sleep(1)


if __name__ == "__main__":
    ROOT.mkdir(parents=True,exist_ok=True)
    guard = win32event.CreateMutex(None,False,"Local\\TelegramAgentUZWatch")
    if win32api.GetLastError() == 183:
        sys.exit(0)
    asyncio.run(watch())
