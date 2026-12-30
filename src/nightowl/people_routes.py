"""Routes for people: who is signed in and how their screens look, inviting and removing, and joining with a link."""
import asyncio
import logging
import time

from aiohttp import web

from . import pages, people
from .auth import CHECKING, LOGINS, SESSIONS, person_of, welcome
from .secure import client_ip
from .webcommon import CFG, db_of, json_body, require_admin, text_of

log = logging.getLogger("nightowl")


def _owner_only(request) -> None:
    if person_of(request) != people.OWNER:
        raise web.HTTPForbidden(text="Only the account set up on the server can do that.")


async def me_get(request):
    require_admin(request, write=False)
    db, person = db_of(request), person_of(request)

    def read():
        kept = people.keeps(db, person)
        return {"id": person, "name": people.name_of(db, person) if person else request.app[CFG].web_user, "owner": person == people.OWNER, "keep": kept, "choices": people.choices(db, person) if kept else {}}
    return web.json_response(await asyncio.to_thread(read))


async def me_choices(request):
    require_admin(request)
    body, db, person = await json_body(request), db_of(request), person_of(request)
    if not await asyncio.to_thread(people.keeps, db, person):
        raise web.HTTPConflict(text="Choices are not kept with this sign-in.")
    await _say(people.choose, db, person, text_of(body, "key", 40), text_of(body, "value", 20000))
    return web.json_response({"ok": True})


async def me_keep(request):
    """Number 0 only: keep my choices with my sign-in. Off forgets what was kept."""
    require_admin(request)
    _owner_only(request)
    on, db = (await json_body(request)).get("on") is True, db_of(request)
    await asyncio.to_thread(db.set_meta, "owner_keep", "1" if on else "0")
    if not on:
        await asyncio.to_thread(db.run, "DELETE FROM choices WHERE person = ?", (people.OWNER,))
    return web.json_response({"keep": on})


async def me_password(request):
    require_admin(request)
    person, body = person_of(request), await json_body(request)
    if person == people.OWNER:
        raise web.HTTPBadRequest(text="Your password is in the server's settings.")
    await _guarded(request, people.change_password, db_of(request), person, text_of(body, "old", people.MAX_PASSWORD), text_of(body, "new", people.MAX_PASSWORD + 1))
    await asyncio.to_thread(request.app[SESSIONS].clear, person)   # a password is changed because someone may know it: every phone signs in again
    return await welcome(request, person)


async def _say(fn, *args):
    """Run fn in a thread; what it refuses becomes a plain answer."""
    try:
        return await asyncio.to_thread(fn, *args)
    except people.PeopleError as err:
        raise web.HTTPBadRequest(text=str(err)) from None


async def _guarded(request, fn, *args):
    """The same for something that checks a secret: one at a time, and a wrong one counts as a wrong password at sign-in."""
    logins, who = request.app[LOGINS], client_ip(request)
    async with request.app[CHECKING]:
        if wait := logins.retry_after(who):
            raise web.HTTPTooManyRequests(text="Too many tries. Wait a few minutes.", headers={"Retry-After": str(wait)})
        try:
            return await asyncio.to_thread(fn, *args)
        except people.PeopleError as err:
            if isinstance(err, people.WrongSecret):
                logins.fail(who)
            raise web.HTTPBadRequest(text=str(err)) from None


async def people_get(request):
    require_admin(request, write=False)
    db, person = db_of(request), person_of(request)
    rows, ends = await asyncio.to_thread(people.everyone, db), await asyncio.to_thread(people.open_invites, db, time.time())
    listed = [{"id": people.OWNER, "name": request.app[CFG].web_user, "created": None}, *rows]
    return web.json_response({"people": [{**p, "you": p["id"] == person} for p in listed], "owner": person == people.OWNER, "invites": ends if person == people.OWNER else [], "min_password": people.MIN_PASSWORD})


async def invite_post(request):
    require_admin(request)
    _owner_only(request)
    token, ends = await _say(people.invite, db_of(request))
    return web.json_response({"token": token, "ends": ends})   # shown once; only a hash is kept


async def invites_cancel(request):
    require_admin(request)
    _owner_only(request)
    await asyncio.to_thread(db_of(request).run, "DELETE FROM invites")
    return web.json_response({"ok": True})


async def person_remove(request):
    require_admin(request)
    _owner_only(request)
    try:
        person = int(request.match_info["id"])
    except ValueError:
        raise web.HTTPBadRequest(text="Bad number.") from None
    if person == people.OWNER:
        raise web.HTTPBadRequest(text="That one is set up on the server.")
    removed = await asyncio.to_thread(people.remove, db_of(request), person)
    await asyncio.to_thread(request.app[SESSIONS].clear, person)   # second: a phone that is signing in right now is either ended here, or finds nobody (auth.welcome)
    return web.json_response({"removed": removed})


async def join_page(request):
    return pages.render(request, "join.html")


async def join_post(request):
    """Open to anyone who has a link that still works. A wrong one counts as a wrong password."""
    require_admin(request)
    body = await json_body(request)
    person = await _guarded(request, people.join, db_of(request), text_of(body, "token", 100), text_of(body, "name", 200), text_of(body, "password", people.MAX_PASSWORD + 1), request.app[CFG].web_user)
    log.info("a person joined with a link")   # no name: the log can end up in a problem report
    return await welcome(request, person)


ROUTES = [web.get("/api/me", me_get), web.post("/api/me/choices", me_choices), web.post("/api/me/keep", me_keep), web.post("/api/me/password", me_password),
          web.get("/api/people", people_get), web.post("/api/people/invite", invite_post), web.post("/api/people/cancel", invites_cancel), web.post("/api/people/{id}/remove", person_remove),
          web.get("/join", join_page), web.post("/api/join", join_post)]
