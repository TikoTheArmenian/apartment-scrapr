from flask import Flask, jsonify, render_template, request

from db import get_last_scan, init_db, list_listings


def _to_int(value: str):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def create_app() -> Flask:
    app = Flask(__name__)
    init_db()

    @app.route('/')
    def dashboard():
        return render_template('dashboard.html')

    @app.route('/api/listings')
    def api_listings():
        min_price = _to_int(request.args.get('min_price', ''))
        max_price = _to_int(request.args.get('max_price', ''))
        bedrooms = _to_int(request.args.get('bedrooms', ''))
        listing_type = request.args.get('listing_type', 'all').strip().lower()
        sort = request.args.get('sort', 'newest').strip().lower()

        rows = list_listings(
            min_price=min_price,
            max_price=max_price,
            bedrooms=bedrooms,
            listing_type=listing_type,
            sort=sort,
            limit=100,
        )
        return jsonify(rows)

    @app.route('/api/status')
    def api_status():
        return jsonify({'last_scan': get_last_scan()})

    return app
