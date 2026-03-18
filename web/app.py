import os
import re
from pathlib import Path

from flask import Flask, jsonify, render_template, request, send_file, session
from werkzeug.exceptions import RequestEntityTooLarge

from web.support import (
    build_crosscheck_summary,
    cleanup_preview_file,
    cleanup_stale_upload_files,
    get_upload_dir,
    get_restriction_options,
    get_supported_image_labels,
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


def get_assetlinks_config():
    package_name = os.environ.get("TWA_ANDROID_PACKAGE_NAME", "").strip()
    raw_fingerprints = [
        value.strip()
        for value in os.environ.get("TWA_SHA256_CERT_FINGERPRINTS", "").split(",")
        if value.strip()
    ]
    fingerprint_pattern = re.compile(r"^(?:[0-9A-F]{2}:){31}[0-9A-F]{2}$")
    fingerprints = []
    invalid_fingerprints = []

    for value in raw_fingerprints:
        normalized = value.replace(" ", "").upper()
        if fingerprint_pattern.match(normalized):
            if normalized not in fingerprints:
                fingerprints.append(normalized)
        else:
            invalid_fingerprints.append(value)

    return {
        "package_name": package_name,
        "sha256_cert_fingerprints": fingerprints,
        "invalid_sha256_cert_fingerprints": invalid_fingerprints,
    }


def create_app():
    app = Flask(__name__)
    web_config = get_web_config()
    app.config["MAX_CONTENT_LENGTH"] = web_config["max_content_length"]
    app.config["SECRET_KEY"] = web_config["secret_key"]
    app.config["WEB_UPLOAD_DIR"] = str(web_config["upload_dir"])
    app.config["WEB_MAX_UPLOAD_MB"] = web_config["max_content_length"] // (1024 * 1024)

    def render_index(**context):
        base_context = {
            "parsed_data": None,
            "display_product": None,
            "serving_size_display": None,
            "barcode_result": None,
            "merged_result": None,
            "recipe_framework": None,
            "crosscheck_summary": None,
            "caution_messages": [],
            "parser_warnings": [],
            "barcode_input": "",
            "restriction_profile": "",
            "restriction_options": get_restriction_options(),
            "error_message": None,
            "session_history": session.get("recent_scans", []),
            "preview_image_url": get_preview_image_url(),
            "max_upload_mb": app.config["WEB_MAX_UPLOAD_MB"],
            "supported_image_types": get_supported_image_labels(),
        }
        base_context.update(context)
        return render_template("index.html", **base_context)

    def get_safe_error_message(error):
        if isinstance(error, ValueError):
            return str(error)
        return (
            "Processing failed. Please try again with a clearer label image, "
            "or use the barcode lookup by itself if available."
        )

    def get_preview_image_url():
        preview_filename = session.get("preview_filename")
        if preview_filename:
            preview_path = Path(app.config["WEB_UPLOAD_DIR"]) / preview_filename
            if preview_path.exists():
                return "/session-preview"
        return None

    @app.get("/")
    def index():
        cleanup_stale_upload_files({session.get("preview_filename")})
        return render_index()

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

    @app.get("/sw.js")
    def service_worker():
        service_worker_path = Path(app.static_folder) / "sw.js"
        response = send_file(service_worker_path, mimetype="application/javascript")
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/.well-known/assetlinks.json")
    def assetlinks():
        assetlinks_config = get_assetlinks_config()
        if assetlinks_config["invalid_sha256_cert_fingerprints"]:
            return jsonify({
                "error": (
                    "Digital Asset Links configuration is invalid. "
                    "TWA_SHA256_CERT_FINGERPRINTS must use colon-separated "
                    "SHA-256 fingerprints."
                )
            }), 500

        if not assetlinks_config["package_name"] or not assetlinks_config["sha256_cert_fingerprints"]:
            return jsonify({
                "error": (
                    "Digital Asset Links not configured. Set "
                    "TWA_ANDROID_PACKAGE_NAME and TWA_SHA256_CERT_FINGERPRINTS "
                    "to enable Android TWA verification."
                )
            }), 404

        response = jsonify([
            {
                "relation": ["delegate_permission/common.handle_all_urls"],
                "target": {
                    "namespace": "android_app",
                    "package_name": assetlinks_config["package_name"],
                    "sha256_cert_fingerprints": assetlinks_config["sha256_cert_fingerprints"],
                },
            }
        ])
        response.headers["Cache-Control"] = "no-cache"
        return response

    @app.post("/")
    def parse_form_upload():
        cleanup_stale_upload_files({session.get("preview_filename")})
        upload = request.files.get("image")
        barcode_input = request.form.get("barcode", "")
        restriction_profile = request.form.get("restriction_profile", "")
        if upload is None or not upload.filename:
            upload = None

        try:
            result = process_web_submission(
                upload=upload,
                barcode_input=barcode_input,
                restriction_profile=restriction_profile,
            )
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

            return render_index(
                parsed_data=result["parsed_data"],
                display_product=result["display_product"],
                serving_size_display=result["serving_size_display"],
                barcode_result=result["barcode_result"],
                merged_result=result["merged_result"],
                recipe_framework=result["recipe_framework"],
                crosscheck_summary=build_crosscheck_summary(result["merged_result"]),
                caution_messages=result["caution_messages"],
                parser_warnings=result["parser_warnings"],
                barcode_input=result["barcode_input"],
                restriction_profile=result["restriction_profile"],
            )
        except ValueError as exc:
            return render_index(
                barcode_input=barcode_input,
                restriction_profile=restriction_profile,
                error_message=get_safe_error_message(exc),
            ), 400
        except Exception as exc:
            app.logger.exception("Unhandled parse error")
            return render_index(
                barcode_input=barcode_input,
                restriction_profile=restriction_profile,
                error_message=get_safe_error_message(exc),
            ), 500

    @app.get("/health")
    def health_check():
        return jsonify({"status": "ok"})

    @app.post("/api/parse")
    def parse_uploaded_image():
        cleanup_stale_upload_files({session.get("preview_filename")})
        upload = request.files.get("image")
        barcode_input = request.form.get("barcode", "")
        restriction_profile = request.form.get("restriction_profile", "")

        try:
            result = process_web_submission(
                upload=upload,
                barcode_input=barcode_input,
                restriction_profile=restriction_profile,
            )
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
                "serving_size_display": result["serving_size_display"],
                "recipe_framework": result["recipe_framework"],
                "caution_messages": result["caution_messages"],
                "parser_warnings": result["parser_warnings"],
                "restriction_profile": result["restriction_profile"],
            })
        except ValueError as exc:
            return jsonify({"error": get_safe_error_message(exc)}), 400
        except Exception as exc:
            app.logger.exception("Unhandled API parse error")
            return jsonify({"error": get_safe_error_message(exc)}), 500

    @app.errorhandler(RequestEntityTooLarge)
    def handle_large_upload(_error):
        message = (
            f"Upload too large. Please choose an image under "
            f"{app.config['WEB_MAX_UPLOAD_MB']} MB."
        )
        if request.path.startswith("/api/"):
            return jsonify({"error": message}), 413
        return render_index(error_message=message), 413

    return app


app = create_app()


if __name__ == "__main__":
    web_config = get_web_config()
    app.run(host=web_config["host"], port=web_config["port"], debug=False)
