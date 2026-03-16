import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file, session

from web.support import (
    build_session_history_entry,
    cleanup_preview_file,
    parse_uploaded_file,
    parse_saved_upload,
    save_upload_file,
    update_session_history,
)


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024
    app.config["SECRET_KEY"] = os.environ.get("WEB_SESSION_SECRET", "local-dev-session-key")

    def get_preview_image_url():
        preview_filename = session.get("preview_filename")
        if preview_filename:
            preview_path = Path(app.root_path) / ".." / "output" / "web_uploads" / preview_filename
            if preview_path.exists():
                return "/session-preview"
        return None

    @app.get("/")
    def index():
        return render_template(
            "index.html",
            parsed_data=None,
            error_message=None,
            session_history=session.get("recent_scans", []),
            preview_image_url=get_preview_image_url(),
        )

    @app.get("/session-preview")
    def session_preview():
        preview_filename = session.get("preview_filename")
        if not preview_filename:
            return ("Preview not available.", 404)

        preview_path = Path(app.root_path) / ".." / "output" / "web_uploads" / preview_filename
        if not preview_path.exists():
            session.pop("preview_filename", None)
            return ("Preview not available.", 404)

        return send_file(preview_path)

    @app.post("/")
    def parse_form_upload():
        upload = request.files.get("image")
        if upload is None or not upload.filename:
            return render_template(
                "index.html",
                parsed_data=None,
                error_message="Please choose an image before parsing.",
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            ), 400

        try:
            temp_path, safe_name = save_upload_file(upload)
            parsed_data = parse_saved_upload(temp_path)
            cleanup_preview_file(session.get("preview_filename"))
            session["preview_filename"] = temp_path.name
            history_entry = build_session_history_entry(upload.filename, parsed_data)
            session["recent_scans"] = update_session_history(
                session.get("recent_scans", []),
                history_entry,
            )
            return render_template(
                "index.html",
                parsed_data=parsed_data,
                error_message=None,
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            )
        except ValueError as exc:
            return render_template(
                "index.html",
                parsed_data=None,
                error_message=str(exc),
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            ), 400
        except Exception as exc:
            return render_template(
                "index.html",
                parsed_data=None,
                error_message=f"Parsing failed: {exc}",
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            ), 500

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok"})

    @app.post("/api/parse")
    def parse_uploaded_image():
        upload = request.files.get("image")
        if upload is None or not upload.filename:
            return jsonify({"error": "No image file was provided."}), 400

        try:
            parsed_data = parse_uploaded_file(upload)
            return jsonify(parsed_data)
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
