import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file, session

from web.support import (
    build_crosscheck_summary,
    cleanup_preview_file,
    process_web_submission,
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
            display_product=None,
            barcode_result=None,
            merged_result=None,
            crosscheck_summary=None,
            caution_messages=[],
            parser_warnings=[],
            barcode_input="",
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
        barcode_input = request.form.get("barcode", "")
        if upload is None or not upload.filename:
            upload = None

        try:
            result = process_web_submission(upload=upload, barcode_input=barcode_input)
            cleanup_preview_file(session.get("preview_filename"))
            if result["preview_filename"]:
                session["preview_filename"] = result["preview_filename"]
            else:
                session.pop("preview_filename", None)

            if result["session_history_entry"]:
                session["recent_scans"] = update_session_history(
                    session.get("recent_scans", []),
                    result["session_history_entry"],
                )

            return render_template(
                "index.html",
                parsed_data=result["parsed_data"],
                display_product=result["display_product"],
                barcode_result=result["barcode_result"],
                merged_result=result["merged_result"],
                crosscheck_summary=build_crosscheck_summary(result["merged_result"]),
                caution_messages=result["caution_messages"],
                parser_warnings=result["parser_warnings"],
                barcode_input=result["barcode_input"],
                error_message=None,
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            )
        except ValueError as exc:
            return render_template(
                "index.html",
                parsed_data=None,
                display_product=None,
                barcode_result=None,
                merged_result=None,
                crosscheck_summary=None,
                caution_messages=[],
                parser_warnings=[],
                barcode_input=barcode_input,
                error_message=str(exc),
                session_history=session.get("recent_scans", []),
                preview_image_url=get_preview_image_url(),
            ), 400
        except Exception as exc:
            return render_template(
                "index.html",
                parsed_data=None,
                display_product=None,
                barcode_result=None,
                merged_result=None,
                crosscheck_summary=None,
                caution_messages=[],
                parser_warnings=[],
                barcode_input=barcode_input,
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
        barcode_input = request.form.get("barcode", "")

        try:
            result = process_web_submission(upload=upload, barcode_input=barcode_input)
            return jsonify({
                "parsed_data": result["parsed_data"],
                "barcode_result": (
                    result["barcode_result"].to_dict()
                    if result["barcode_result"] else None
                ),
                "merged_result": (
                    result["merged_result"].to_dict()
                    if result["merged_result"] else None
                ),
                "display_product": result["display_product"],
                "caution_messages": result["caution_messages"],
                "parser_warnings": result["parser_warnings"],
            })
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        except Exception as exc:
            return jsonify({"error": str(exc)}), 500

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
