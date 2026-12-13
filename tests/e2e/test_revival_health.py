"""The gateway's status pages do not hand out the child's questions. Brief section 8.

Upstream's /health and /api/revival/status answered on all four ports, to any
caller, with the last 40 entries of the gateway's log. That log holds every
question the child asked and everything that was heard and translated. The brief
asks for a passphrase before anyone can read the child's records, so the entries
go only to a caller that carries the hub's API token.
"""

from tests.revival_rig import Gateway


async def test_the_status_pages_keep_the_questions_from_a_caller_without_the_token():
    async with Gateway(api_token="s3cret") as gateway:
        await gateway.ask("恐龙为什么会灭绝")

        for path in ("/health", "/api/revival/status"):
            shown_to_anyone = await gateway.http.get(path)
            assert shown_to_anyone.status_code == 200
            body = shown_to_anyone.json()
            assert body["ok"] is True
            assert body["asr_backend"] != "uninitialized"
            assert body["bound_ports"]
            assert body["counters"]
            assert "recent_logs" not in body
            assert "恐龙" not in shown_to_anyone.text

            shown_to_the_owner = await gateway.http.get(
                path, headers={"Authorization": "Bearer s3cret"}
            )
            assert shown_to_the_owner.status_code == 200
            assert "恐龙为什么会灭绝" in shown_to_the_owner.text

            wrong = await gateway.http.get(path, headers={"Authorization": "Bearer nope"})
            assert "恐龙" not in wrong.text
