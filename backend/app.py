from flask import Flask, render_template, request, redirect, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
import os
from werkzeug.utils import secure_filename
import requests
from bs4 import BeautifulSoup

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['UPLOAD_FOLDER'] = os.path.join(BASE_DIR, 'static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

app.config['SECRET_KEY'] = os.environ.get("SECRET_KEY", "supersecretkey")
database_url = os.environ.get("DATABASE_URL")

if database_url:
    app.config['SQLALCHEMY_DATABASE_URI'] = database_url
else:
    app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql://postgres:RIW481wei81@localhost:5432/manhunt_db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)

@app.before_request
def check_deleted_or_blocked_user():
    allowed_paths = ["/login", "/register"]

    if request.path.startswith("/static/"):
        return

    if "user_id" in session:
        user = User.query.get(session["user_id"])

        if not user:
            session.pop("user_id", None)
            return redirect("/login")

        if user.is_blocked and request.path not in allowed_paths:
            session.pop("user_id", None)
            return redirect("/login")

@app.context_processor
def inject_user_for_layout():
    user_for_layout = None

    if "user_id" in session:
        user_for_layout = User.query.get(session["user_id"])

    return dict(user_for_layout=user_for_layout)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    public_tag = db.Column(db.String(20), unique=True, nullable=True)

    username = db.Column(db.String(150))
    email = db.Column(db.String(150), unique=True)
    password = db.Column(db.String(200))

    avatar = db.Column(db.String(300), nullable=True)

    role = db.Column(db.String(20), default="user")
    is_blocked = db.Column(db.Boolean, default=False)


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    sender_id = db.Column(db.Integer, nullable=False)
    receiver_id = db.Column(db.Integer, nullable=False)

    text = db.Column(db.Text, nullable=True)
    image = db.Column(db.String(300), nullable=True)

    link = db.Column(db.String(500), nullable=True)
    music_title = db.Column(db.String(300), nullable=True)
    music_artist = db.Column(db.String(300), nullable=True)
    music_image = db.Column(db.String(500), nullable=True)


def generate_public_tag():
    last_user = User.query.order_by(User.id.desc()).first()

    if not last_user:
        return "1"

    if last_user.public_tag and last_user.public_tag.startswith("#"):
        try:
            last_number = int(last_user.public_tag[1:])
            return f"#{last_number + 1}"
        except ValueError:
            return f"#{last_user.id + 1}"

    return f"#{last_user.id + 1}"


def extract_music_metadata(url):
    try:
        headers = {
            "User-Agent": "Mozilla/5.0"
        }

        response = requests.get(url, headers=headers, timeout=10)
        if response.status_code != 200:
            return None, None, None

        soup = BeautifulSoup(response.text, "html.parser")

        title = None
        image = None

        og_title = soup.find("meta", property="og:title")
        if og_title and og_title.get("content"):
            title = og_title.get("content").strip()

        og_image = soup.find("meta", property="og:image")
        if og_image and og_image.get("content"):
            image = og_image.get("content").strip()

        if not title:
            if soup.title and soup.title.string:
                title = soup.title.string.strip()

        artist = None

        if title and " - " in title:
            parts = title.split(" - ", 1)
            artist = parts[0].strip()
            title = parts[1].strip()
        elif title and "|" in title:
            parts = title.split("|", 1)
            title = parts[0].strip()

        return title, artist, image

    except Exception:
        return None, None, None




@app.route("/")
def home():
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form["username"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])

        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            return "A user with this email exists"

        user = User(
            username=username,
            email=email,
            password=password,
            public_tag=generate_public_tag(),
            role="user",
            is_blocked=False
        )

        existing_users_count = User.query.count()
        if existing_users_count == 0:
            user.role = "admin"

        db.session.add(user)
        db.session.commit()

        return redirect("/login")

    return render_template("register.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            if user.is_blocked:
                return "You Are Blocked"

            session["user_id"] = user.id
            return redirect("/profile")

        return "Incorrect data"

    return render_template("login.html")


@app.route("/profile")
def profile():
    if "user_id" not in session:
        return redirect("/login")

    user = User.query.get(session["user_id"])
    return render_template("profile.html", user=user)

@app.route("/edit-profile", methods=["GET", "POST"])
def edit_profile():
    if "user_id" not in session:
        return redirect("/login")

    user = User.query.get(session["user_id"])

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        email = request.form.get("email", "").strip()
        file = request.files.get("avatar")

        if username:
            user.username = username

        if email:
            existing_user = User.query.filter(User.email == email, User.id != user.id).first()
            if existing_user:
                return "This Email Is Already Taken"
            user.email = email

        if file and file.filename:
            filename = secure_filename(file.filename)
            avatar_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(avatar_path)
            user.avatar = filename

        db.session.commit()
        return redirect("/profile")

    return render_template("edit_profile.html", user=user)


@app.route("/user/<int:user_id>")
def user_profile(user_id):
    user = User.query.get_or_404(user_id)
    return render_template("profile.html", user=user)


@app.route("/search")
def search():
    query = request.args.get("q", "").strip()

    users = []
    if query:
        current_user_id = session.get("user_id")

        users = User.query.filter(
            User.username.ilike(f"%{query}%"),
            User.is_blocked == False,
            User.id != current_user_id
        ).all()

    return render_template("search.html", users=users, query=query)


@app.route("/chat/<int:user_id>", methods=["GET", "POST"])
def chat(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user_id = session["user_id"]
    other_user = User.query.get_or_404(user_id)

    current_user = User.query.get(current_user_id)

    if current_user.is_blocked:
     return "Your Account Has Been Blocked"

    if other_user.is_blocked:
      return "This User Is Unavailable"

    if request.method == "POST":
        text = request.form.get("text", "").strip()
        file = request.files.get("image")

        filename = None
        link = None
        music_title = None
        music_artist = None
        music_image = None

        if file and file.filename:
            filename = secure_filename(file.filename)
            upload_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(upload_path)

        if text.startswith("http://") or text.startswith("https://"):
            link = text
            music_title, music_artist, music_image = extract_music_metadata(link)

        if text or filename or link:
            message = Message(
                sender_id=current_user_id,
                receiver_id=user_id,
                text=text if not link else None,
                image=filename,
                link=link,
                music_title=music_title,
                music_artist=music_artist,
                music_image=music_image
            )
            db.session.add(message)
            db.session.commit()

        return redirect(f"/chat/{user_id}")

    messages = Message.query.filter(
        ((Message.sender_id == current_user_id) & (Message.receiver_id == user_id)) |
        ((Message.sender_id == user_id) & (Message.receiver_id == current_user_id))
    ).all()

    return render_template(
        "chat.html",
        messages=messages,
        other_user=other_user,
        current_user_id=current_user_id
    )


@app.route("/chats")
def chats():
    if "user_id" not in session:
        return redirect("/login")

    current_user_id = session["user_id"]

    messages = Message.query.filter(
        (Message.sender_id == current_user_id) |
        (Message.receiver_id == current_user_id)
    ).order_by(Message.id.desc()).all()

    chat_map = {}

    for msg in messages:
        other_user_id = msg.receiver_id if msg.sender_id == current_user_id else msg.sender_id

        if other_user_id not in chat_map:
            user = User.query.filter_by(id=other_user_id, is_blocked=False).first()
            if user:
                preview = None

                if msg.text:
                    preview = msg.text
                elif msg.image:
                    preview = "Image"
                elif msg.link:
                    preview = f"{msg.music_title or 'Link'}"
                else:
                    preview = "Message"

                chat_map[other_user_id] = {
                    "user": user,
                    "preview": preview
                }

    chats = list(chat_map.values())

    return render_template("chats.html", chats=chats)


@app.route("/friends")
def friends():
    if "user_id" not in session:
        return redirect("/login")

    current_user_id = session["user_id"]

    users = User.query.filter(
        User.is_blocked == False,
        User.id != current_user_id
    ).all()

    return render_template("friends.html", users=users)


@app.route("/admin")
def admin():
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    users = User.query.order_by(User.id.asc()).all()
    return render_template("admin.html", users=users, current_user=current_user)


@app.route("/admin/block/<int:user_id>")
def block_user(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        return "You Can't Block Yourself"

    user.is_blocked = True
    db.session.commit()

    return redirect("/admin")


@app.route("/admin/unblock/<int:user_id>")
def unblock_user(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    user = User.query.get_or_404(user_id)
    user.is_blocked = False
    db.session.commit()

    return redirect("/admin")


@app.route("/admin/delete/<int:user_id>")
def delete_user(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        return "You Can't delete Yourself"

    Message.query.filter(
        (Message.sender_id == user.id) | (Message.receiver_id == user.id)
    ).delete()

    db.session.delete(user)
    db.session.commit()

    return redirect("/admin")


@app.route("/admin/make-admin/<int:user_id>")
def make_admin(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    user = User.query.get_or_404(user_id)
    user.role = "admin"
    db.session.commit()

    return redirect("/admin")


@app.route("/admin/make-user/<int:user_id>")
def make_user(user_id):
    if "user_id" not in session:
        return redirect("/login")

    current_user = User.query.get(session["user_id"])
    if not current_user or current_user.role != "admin":
        return "Access Denied"

    user = User.query.get_or_404(user_id)

    if user.id == current_user.id:
        return "You Can't Remove the admin from Yourself"

    user.role = "user"
    db.session.commit()

    return redirect("/admin")


@app.route("/logout")
def logout():
    session.pop("user_id", None)
    return redirect("/login")


with app.app_context():
    db.create_all()

if __name__ == "__main__":
    app.run(debug=True)