"""Railway worker. No interactive login, HTTP endpoint or credential logging."""

import asyncio
import json
import os
import signal

from telethon import TelegramClient, events
from telethon.sessions import StringSession

import agent
import flash
from privacy import Memory


def load_preferences(memory, account):
    legacy = agent.load(agent.STATE) if agent.STATE.exists() else {}
    if not memory:
        if legacy.get("encrypted"):
            raise RuntimeError("Memory key required for encrypted preferences")
        return legacy if legacy.get("owner_id", account) == account else {}
    prefs = memory.preferences()
    if prefs is not None:
        return prefs
    if legacy.get("encrypted") and legacy.get("owner_id") == account:
        raise RuntimeError("Missing preferences")
    prefs = legacy.copy() if legacy.get("owner_id", account) == account else {}
    prefs["owner_id"] = account
    memory.save_preferences(prefs)
    if memory.preferences() != prefs:
        raise RuntimeError("Settings migration failed")
    if legacy.get("owner_id", account) == account:
        agent.save(agent.STATE, {"owner_id": account, "encrypted": True})
    return prefs


def provider(config):
    return flash.Gemini(config["gemini_key"])


async def serve(config, stop):
    client = TelegramClient(
        StringSession(config["session"]),
        int(config["app_id"]),
        config["secret"],
        device_model="Agent UZ Railway",
        flood_sleep_threshold=0,
    )
    try:
        await client.connect()
        if not await client.is_user_authorized():
            raise PermissionError()
        me = await client.get_me()
        if not me or me.bot:
            raise PermissionError()
        client.me_id = me.id
        memory = None
        if config.get("memory_key"):
            memory = Memory(agent.ROOT, bytes.fromhex(config["memory_key"]), me.id)
            memory.expire()
            print("Encrypted memory ready")
        prefs = load_preferences(memory, me.id)
        if memory:
            print("Encrypted preferences ready")
        handler = agent.Agent(
            client,
            prefs,
            True,
            provider(config),
            memory=memory,
        )
        client.add_event_handler(handler.handle, events.NewMessage())
        client.add_event_handler(handler.reaction, events.Raw(agent.types.UpdateMessageReactions))
        print("READY: Telegram connected")
        waiter = asyncio.create_task(stop.wait())
        try:
            while True:
                done, _ = await asyncio.wait(
                    [client.disconnected, waiter], timeout=3600, return_when=asyncio.FIRST_COMPLETED
                )
                if done:
                    break
                if memory:
                    memory.expire()
        finally:
            waiter.cancel()
            await handler.close()
    finally:
        await client.disconnect()


async def run():
    os.umask(0o077)
    stop = asyncio.Event()
    asyncio.get_running_loop().add_signal_handler(signal.SIGTERM, stop.set)
    raw = os.environ.pop("AGENT_CONFIG", "")
    if not raw:
        print("WAITING: run railway_setup.py, then redeploy")
        await stop.wait()
        return
    if not os.environ.get("RAILWAY_VOLUME_MOUNT_PATH") == "/data":
        raise RuntimeError("Mount Railway volume at /data")
    config = json.loads(raw)
    config.pop("key", None)
    config["memory_key"] = os.environ.pop("AGENT_MEMORY_KEY", "")
    config["gemini_key"] = os.environ.pop("GEMINI_API_KEY", "").strip()
    os.environ.pop("DEEPSEEK_API_KEY", None)
    os.environ.pop("GROQ_API_KEY", None)
    if not config["gemini_key"]:
        print("WAITING: GEMINI_API_KEY required")
        await stop.wait()
        return
    print("Gemini 3.5 Flash-Lite configured")
    delay = 5
    while not stop.is_set():
        try:
            await serve(config, stop)
            delay = 5
        except PermissionError:
            print("LOGIN REQUIRED: refresh Telegram session")
            await stop.wait()
        except Exception as exc:
            print("RETRY:", type(exc).__name__)
        if not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), delay)
            except TimeoutError:
                delay = min(120, delay * 2)


if __name__ == "__main__":
    try:
        asyncio.run(run())
    except Exception as exc:
        print("STARTUP ERROR:", type(exc).__name__)
        raise SystemExit(1) from None
