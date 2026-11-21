import os
from typing import Optional
from flask import Flask, jsonify, render_template, request

from water_meter_ocr.config import Settings
from water_meter_ocr.pipeline import WaterMeterPipeline


def create_flask_app(
    pipeline: Optional[WaterMeterPipeline] = None,
    settings: Optional[Settings] = None,
    use_dummy: bool = False,
) -> Flask:
    """Flask application factory for Water Meter OCR service (Web UI & API)."""
    cfg = settings or Settings()
    pipe = pipeline or WaterMeterPipeline(settings=cfg, use_dummy=use_dummy)

    template_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
    app = Flask(cfg.app_name, template_folder=template_dir)
    app.config["MAX_CONTENT_LENGTH"] = cfg.max_upload_size_mb * 1024 * 1024

    @app.route("/", methods=["GET"])
    def index():
        """Render White Theme Web Test Bench."""
        return render_template("index.html")

    @app.route("/health", methods=["GET"])
    def health():
        return jsonify({
            "status": "ok",
            "app": cfg.app_name,
            "dummy_mode": pipe.use_dummy,
        })


    @app.route("/api/v1/ocr/water-meter", methods=["POST"])
    def ocr_meter():
        if "file" not in request.files:
            return jsonify({
                "success": False,
                "data": None,
                "error": "No 'file' field found in multipart form request",
            }), 400

        file_storage = request.files["file"]
        if not file_storage or file_storage.filename == "":
            return jsonify({
                "success": False,
                "data": None,
                "error": "Empty or missing file upload",
            }), 400

        content = file_storage.read()
        res = pipe.process_image_bytes(content)
        return jsonify(res.model_dump()), 200

    return app


# Default WSGI app instance
flask_app = create_flask_app()

if __name__ == "__main__":
    flask_app.run(host="0.0.0.0", port=5000, debug=True)
