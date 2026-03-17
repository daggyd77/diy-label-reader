import os
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file, session

from web.support import (
    build_crosscheck_summary,
    cleanup_preview_file,
    get_upload_dir,
    process_web_submission,
    update_session_history,
)


def get_web_config():
    max_upload_mb = int(os.environ.get("WEB_MAX_UPLOAD_MB", "16"))
    return {
        "secret_key": os.environ.get("WEB_SESSION_SECRET", "local-dev-session-key"),
        "max_content_length": max_upload_mb * 1024 * 1024,
        "host": os.environ.get("WEB_HOST", "0.0.0.0"),
        "port": int(os.environ.get("WEB_PORT", os.environ.get("PORT", "5000"))),
        "upload_dir": get_upload_dir(),
    }


def create_app():
    app = Flask(__name__)
    web_config = get_web_config()
    app.config["MAX_CONTENT_LENGTH"] = web_config["max_content_length"]
    app.config["SECRET_KEY"] = web_config["secret_key"]
    app.config["WEB_UPLOAD_DIR"] = str(web_config["upload_dir"])

    def get_preview_image_url():
        preview_filename = session.get("preview_filename")
        if preview_filename:
            preview_path = Path(app.config["WEB_UPLOAD_DIR"]) / preview_filename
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

        preview_path = Path(app.config["WEB_UPLOAD_DIR"]) / preview_filename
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
    web_config = get_web_config()
    app.run(host=web_config["host"], port=web_config["port"], debug=False)
