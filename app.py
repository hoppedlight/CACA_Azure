import os
import socket
from flask import Flask, request, redirect, url_for, render_template_string, jsonify
from flask_sqlalchemy import SQLAlchemy

app = Flask(__name__)

database_url = os.environ.get("DATABASE_URL", "sqlite:///events.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg2://", 1)
elif database_url.startswith("postgresql://") and "+psycopg2" not in database_url:
    database_url = database_url.replace("postgresql://", "postgresql+psycopg2://", 1)

app.config["SQLALCHEMY_DATABASE_URI"] = database_url
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db = SQLAlchemy(app)


class Event(db.Model):
    __tablename__ = "events"
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(120), nullable=False)
    event_date = db.Column(db.String(40), nullable=False)
    location = db.Column(db.String(120), nullable=False)
    capacity = db.Column(db.Integer, nullable=False, default=20)
    bookings = db.relationship("Booking", backref="event", cascade="all, delete-orphan", lazy=True)

    @property
    def seats_left(self):
        return max(0, self.capacity - len(self.bookings))


class Booking(db.Model):
    __tablename__ = "bookings"
    id = db.Column(db.Integer, primary_key=True)
    event_id = db.Column(db.Integer, db.ForeignKey("events.id"), nullable=False)
    attendee_name = db.Column(db.String(100), nullable=False)
    attendee_email = db.Column(db.String(120), nullable=False)


def init_db():
    with app.app_context():
        db.create_all()
        if Event.query.count() == 0:
            sample_events = [
                Event(title="Cloud & Kubernetes Workshop", event_date="2026-12-15", location="Wrocław Tech Hub", capacity=15),
                Event(title="Terraform IaC Deep Dive", event_date="2026-12-20", location="WSB Merito Aula A", capacity=25),
            ]
            db.session.add_all(sample_events)
            db.session.commit()


HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>EventBooking Cloud App</title>
    <style>
        body { font-family: system-ui, sans-serif; max-width: 900px; margin: 2rem auto; padding: 0 1rem; background: #f6f8fa; color: #1f2328; }
        .banner { background: #0969da; color: white; padding: 1rem 1.5rem; border-radius: 8px; display: flex; justify-content: space-between; align-items: center; }
        .badge { background: rgba(255,255,255,0.2); padding: 0.25rem 0.6rem; border-radius: 4px; font-size: 0.85rem; }
        .card { background: white; border: 1px solid #d0d7de; border-radius: 8px; padding: 1.25rem; margin-top: 1.25rem; }
        form.inline { display: flex; gap: 0.5rem; flex-wrap: wrap; margin-top: 0.75rem; }
        input, button { padding: 0.5rem 0.75rem; border-radius: 6px; border: 1px solid #d0d7de; font-size: 0.9rem; }
        button { background: #1f883d; color: white; border: none; cursor: pointer; font-weight: 600; }
        button:disabled { background: #8c959f; cursor: not-allowed; }
        button.cancel { background: #cf222e; padding: 0.2rem 0.5rem; font-size: 0.8rem; margin-left: 0.5rem; }
        ul { padding-left: 1.2rem; margin: 0.5rem 0 0; }
        li { margin-bottom: 0.3rem; }
    </style>
</head>
<body>
    <div class="banner">
        <div>
            <h2 style="margin:0;">EventBooking Portal</h2>
            <small>Connected DB: {{ db_backend }}</small>
        </div>
        <div>
            <span class="badge">Version: {{ app_version }}</span>
            <span class="badge">Host/Pod: {{ hostname }}</span>
        </div>
    </div>

    <div class="card">
        <h3 style="margin-top:0;">Create New Event</h3>
        <form class="inline" action="{{ url_for('create_event') }}" method="POST">
            <input type="text" name="title" placeholder="Event Title" required>
            <input type="date" name="event_date" required>
            <input type="text" name="location" placeholder="Location" required>
            <input type="number" name="capacity" placeholder="Capacity" min="1" value="20" required style="width:95px;">
            <button type="submit">Add Event</button>
        </form>
    </div>

    {% for event in events %}
    <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center;">
            <h3 style="margin:0;">{{ event.title }}</h3>
            <strong>{{ event.seats_left }} / {{ event.capacity }} seats left</strong>
        </div>
        <p style="color:#57606a; margin:0.4rem 0;">Date: {{ event.event_date }} | Location: {{ event.location }}</p>

        <form class="inline" action="{{ url_for('book_event', event_id=event.id) }}" method="POST">
            <input type="text" name="attendee_name" placeholder="Your Name" required {% if event.seats_left == 0 %}disabled{% endif %}>
            <input type="email" name="attendee_email" placeholder="Your Email" required {% if event.seats_left == 0 %}disabled{% endif %}>
            <button type="submit" {% if event.seats_left == 0 %}disabled{% endif %}>
                {{ "Book Ticket" if event.seats_left > 0 else "Sold Out" }}
            </button>
        </form>

        {% if event.bookings %}
        <div style="margin-top:0.9rem;">
            <small><strong>Registered Attendees:</strong></small>
            <ul>
                {% for b in event.bookings %}
                <li>
                    {{ b.attendee_name }} ({{ b.attendee_email }})
                    <form action="{{ url_for('cancel_booking', booking_id=b.id) }}" method="POST" style="display:inline;">
                        <button type="submit" class="cancel">Cancel</button>
                    </form>
                </li>
                {% endfor %}
            </ul>
        </div>
        {% endif %}
    </div>
    {% endfor %}
</body>
</html>
"""


@app.route("/")
def home():
    events = Event.query.order_by(Event.id.asc()).all()
    db_backend = "PostgreSQL" if "postgresql" in app.config["SQLALCHEMY_DATABASE_URI"] else "SQLite (Local)"
    return render_template_string(
        HTML_TEMPLATE,
        events=events,
        app_version=os.environ.get("APP_VERSION", "1.0"),
        hostname=socket.gethostname(),
        db_backend=db_backend,
    )


@app.route("/events", methods=["POST"])
def create_event():
    new_event = Event(
        title=request.form["title"],
        event_date=request.form["event_date"],
        location=request.form["location"],
        capacity=int(request.form.get("capacity", 20)),
    )
    db.session.add(new_event)
    db.session.commit()
    return redirect(url_for("home"))


@app.route("/book/<int:event_id>", methods=["POST"])
def book_event(event_id):
    event = Event.query.get_or_404(event_id)
    if event.seats_left > 0:
        booking = Booking(
            event_id=event.id,
            attendee_name=request.form["attendee_name"],
            attendee_email=request.form["attendee_email"],
        )
        db.session.add(booking)
        db.session.commit()
    return redirect(url_for("home"))


@app.route("/cancel/<int:booking_id>", methods=["POST"])
def cancel_booking(booking_id):
    booking = Booking.query.get_or_404(booking_id)
    db.session.delete(booking)
    db.session.commit()
    return redirect(url_for("home"))


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "version": os.environ.get("APP_VERSION", "1.0"),
        "hostname": socket.gethostname(),
        "total_events": Event.query.count(),
    })


init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)