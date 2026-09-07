"""Optional voice stream boundary. Voice is intentionally disabled in first release."""
from .access import user_identity


def register_stream(sock, path="/secondbrain/stream/<workspace_id>/<conversation_id>"):
    @sock.route(path, endpoint="secondbrain_stream")
    def secondbrain_stream(ws, workspace_id, conversation_id):
        # Keep the route explicit so clients get a safe capability response rather than a
        # half-connected model session. No audio is accepted until a future release wires TTS.
        if not user_identity():
            ws.send('{"error":"authentication_required"}')
            return
        ws.send('{"error":"voice_disabled","message":"Voice answers are not enabled yet."}')
