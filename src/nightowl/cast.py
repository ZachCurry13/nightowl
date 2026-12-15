"""Plays a sound on a Cast speaker (Google Home, Nest) by its address, with no network search.
The library is imported late, so the rest of NightOwl runs even if it is missing. These calls block: run them in a thread."""
import uuid

PORT = 8009
TIMEOUT = 10


class CastError(Exception):
    pass


def _connect(host: str):
    try:
        from pychromecast import Chromecast
        from pychromecast.models import CastInfo, HostServiceInfo
    except ImportError:
        raise CastError("The speaker library is not installed") from None
    info = CastInfo({HostServiceInfo(host, PORT)}, uuid.uuid4(), None, None, host, PORT, "audio", None)   # "audio" skips a lookup on the speaker
    cast = None
    try:
        cast = Chromecast(info, tries=1, timeout=TIMEOUT, retry_wait=1)
        cast.wait(timeout=TIMEOUT)
    except Exception as err:
        if cast:
            cast.disconnect(timeout=0)   # do not leave its worker thread running
        raise CastError(f"Could not reach the speaker on port {PORT}. Check its address (a router or the wrong device will not answer) and that this server may connect to it ({type(err).__name__})") from None
    return cast


def play(host: str, url: str, volume: float, mime: str = "audio/wav") -> None:
    """Set the volume first, then start the sound."""
    cast = _connect(host)
    try:
        cast.set_volume(volume)
        cast.media_controller.play_media(url, mime, stream_type="BUFFERED", title="NightOwl")
        cast.media_controller.block_until_active(timeout=TIMEOUT)
    except Exception as err:
        raise CastError(f"The speaker would not play it ({type(err).__name__})") from None
    finally:
        cast.disconnect(timeout=0)


def state(host: str) -> str:
    """'playing', 'finished' (the sound ran out), 'stopped' (someone stopped it, or another app took over) or 'paused'."""
    cast = _connect(host)
    try:
        cast.media_controller.update_status()
        mc = cast.media_controller.status
        if cast.app_id != "CC1AD845":   # the default media player is not the one running
            return "stopped"
        if mc.player_state in ("PLAYING", "BUFFERING"):
            return "playing"
        if mc.player_state == "PAUSED":
            return "paused"
        return "finished" if mc.idle_reason == "FINISHED" else "stopped"
    except Exception as err:
        raise CastError(f"Could not read the speaker ({type(err).__name__})") from None
    finally:
        cast.disconnect(timeout=0)


def stop(host: str) -> None:
    cast = _connect(host)
    try:
        cast.quit_app()
    except Exception as err:
        raise CastError(f"The speaker would not stop ({type(err).__name__})") from None
    finally:
        cast.disconnect(timeout=0)
