# app.py - Flask Backend for Rental Marketplace
from flask import Flask, render_template, request, jsonify, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from datetime import datetime
import os

# ------------------- Flask Setup -------------------
app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-change-in-production'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///rentals.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

db = SQLAlchemy(app)

# Ensure upload folder exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)


# ------------------- Database Models -------------------
class User(db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(200), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    items = db.relationship('Item', backref='owner', lazy=True, foreign_keys='Item.owner_id')
    rentals = db.relationship('Rental', backref='renter', lazy=True, foreign_keys='Rental.renter_id')


class Item(db.Model):
    __tablename__ = 'items'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    price = db.Column(db.Float, nullable=False)
    price_type = db.Column(db.String(20), default='day')
    location = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(300), default='default.jpg')
    owner_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    available = db.Column(db.Boolean, default=True)

    rentals = db.relationship('Rental', backref='item', lazy=True)
    reviews = db.relationship('Review', backref='item', lazy=True)


class Rental(db.Model):
    __tablename__ = 'rentals'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'), nullable=False)
    renter_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    start_date = db.Column(db.Date, nullable=False)
    end_date = db.Column(db.Date, nullable=False)
    status = db.Column(db.String(20), default='pending')
    total_price = db.Column(db.Float, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


class Review(db.Model):
    __tablename__ = 'reviews'
    id = db.Column(db.Integer, primary_key=True)
    item_id = db.Column(db.Integer, db.ForeignKey('items.id'), nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='reviews')


# ------------------- Helper -------------------
def get_average_rating(item_id):
    reviews = Review.query.filter_by(item_id=item_id).all()
    if not reviews:
        return 0
    return round(sum(r.rating for r in reviews) / len(reviews), 1)


# ------------------- Routes -------------------
@app.route('/')
def index():
    return render_template('index.html')


@app.route('/api/items', methods=['GET'])
def get_items():
    query = Item.query.filter_by(available=True)

    # Filters
    search = request.args.get('search', '')
    category = request.args.get('category', '')
    location = request.args.get('location', '')
    min_price = request.args.get('min_price', type=float)
    max_price = request.args.get('max_price', type=float)

    if search:
        query = query.filter(Item.title.ilike(f'%{search}%'))
    if category:
        query = query.filter_by(category=category)
    if location:
        query = query.filter(Item.location.ilike(f'%{location}%'))
    if min_price:
        query = query.filter(Item.price >= min_price)
    if max_price:
        query = query.filter(Item.price <= max_price)

    items = query.all()
    return jsonify([
        {
            'id': item.id,
            'title': item.title,
            'category': item.category,
            'price': item.price,
            'price_type': item.price_type,
            'location': item.location,
            'description': item.description,
            'image': item.image,
            'owner_name': item.owner.name,
            'rating': get_average_rating(item.id)
        } for item in items
    ])


@app.route('/api/item/<int:id>', methods=['GET'])
def get_item(id):
    item = Item.query.get_or_404(id)
    reviews = Review.query.filter_by(item_id=id).all()
    return jsonify({
        'id': item.id,
        'title': item.title,
        'category': item.category,
        'price': item.price,
        'price_type': item.price_type,
        'location': item.location,
        'description': item.description,
        'image': item.image,
        'owner_id': item.owner_id,
        'owner_name': item.owner.name,
        'owner_email': item.owner.email,
        'rating': get_average_rating(id),
        'reviews': [{
            'id': r.id,
            'user_name': r.user.name,
            'rating': r.rating,
            'comment': r.comment,
            'created_at': r.created_at.strftime('%Y-%m-%d')
        } for r in reviews]
    })


@app.route('/api/signup', methods=['POST'])
def signup():
    data = request.json
    if User.query.filter_by(email=data['email']).first():
        return jsonify({'error': 'Email already registered'}), 400

    user = User(
        name=data['name'],
        email=data['email'],
        password_hash=generate_password_hash(data['password'])
    )
    db.session.add(user)
    db.session.commit()

    session['user_id'] = user.id
    session['user_name'] = user.name
    return jsonify({'message': 'Signup successful', 'user_id': user.id})


@app.route('/api/login', methods=['POST'])
def login():
    data = request.json
    user = User.query.filter_by(email=data['email']).first()
    if user and check_password_hash(user.password_hash, data['password']):
        session['user_id'] = user.id
        session['user_name'] = user.name
        return jsonify({'message': 'Login successful', 'user_name': user.name})
    return jsonify({'error': 'Invalid credentials'}), 401


@app.route('/api/logout', methods=['POST'])
def logout():
    session.clear()
    return jsonify({'message': 'Logged out'})


@app.route('/api/check-auth', methods=['GET'])
def check_auth():
    if 'user_id' in session:
        return jsonify({'logged_in': True, 'user_name': session['user_name']})
    return jsonify({'logged_in': False})


@app.route('/api/list-item', methods=['POST'])
def list_item():
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    data = request.form

    # Handle image upload
    image_filename = 'default.jpg'
    if 'image' in request.files:
        file = request.files['image']
        if file.filename != '':
            filename = secure_filename(file.filename)
            timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
            image_filename = f"{timestamp}_{filename}"
            file.save(os.path.join(app.config['UPLOAD_FOLDER'], image_filename))

    item = Item(
        title=data['title'],
        category=data['category'],
        price=float(data['price']),
        price_type=data.get('price_type', 'day'),
        location=data['location'],
        description=data['description'],
        image=image_filename,
        owner_id=session['user_id']
    )
    db.session.add(item)
    db.session.commit()
    return jsonify({'message': 'Item listed successfully', 'item_id': item.id})


@app.route('/api/rent/<int:id>', methods=['POST'])
def rent_item(id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    data = request.json
    item = Item.query.get_or_404(id)

    if item.owner_id == session['user_id']:
        return jsonify({'error': 'Cannot rent your own item'}), 400

    start_date = datetime.strptime(data['start_date'], '%Y-%m-%d').date()
    end_date = datetime.strptime(data['end_date'], '%Y-%m-%d').date()
    days = (end_date - start_date).days + 1

    rental = Rental(
        item_id=id,
        renter_id=session['user_id'],
        start_date=start_date,
        end_date=end_date,
        total_price=item.price * days,
        status='confirmed'
    )
    db.session.add(rental)
    db.session.commit()
    return jsonify({'message': 'Rental booked successfully', 'rental_id': rental.id})


@app.route('/api/my-rentals', methods=['GET'])
def my_rentals():
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    # Items I'm renting
    my_bookings = Rental.query.filter_by(renter_id=session['user_id']).all()
    bookings_data = [{
        'id': r.id,
        'item_title': r.item.title,
        'item_image': r.item.image,
        'start_date': r.start_date.strftime('%Y-%m-%d'),
        'end_date': r.end_date.strftime('%Y-%m-%d'),
        'total_price': r.total_price,
        'status': r.status,
        'owner_name': r.item.owner.name
    } for r in my_bookings]

    # Items I've listed
    my_items = Item.query.filter_by(owner_id=session['user_id']).all()
    items_data = [{
        'id': item.id,
        'title': item.title,
        'category': item.category,
        'price': item.price,
        'location': item.location,
        'image': item.image,
        'available': item.available,
        'rental_count': len(item.rentals)
    } for item in my_items]

    return jsonify({'bookings': bookings_data, 'listed_items': items_data})


@app.route('/api/review/<int:item_id>', methods=['POST'])
def add_review(item_id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    data = request.json
    review = Review(
        item_id=item_id,
        user_id=session['user_id'],
        rating=data['rating'],
        comment=data.get('comment', '')
    )
    db.session.add(review)
    db.session.commit()
    return jsonify({'message': 'Review added successfully'})


@app.route('/api/delete-item/<int:id>', methods=['DELETE'])
def delete_item(id):
    if 'user_id' not in session:
        return jsonify({'error': 'Not authenticated'}), 401

    item = Item.query.get_or_404(id)
    if item.owner_id != session['user_id']:
        return jsonify({'error': 'Unauthorized'}), 403

    db.session.delete(item)
    db.session.commit()
    return jsonify({'message': 'Item deleted successfully'})


# ------------------- Database Init -------------------
def init_db():
    with app.app_context():
        db.create_all()

        # Seed only if DB empty
        if User.query.first():
            return

        users = [
            User(name='John Doe', email='john@example.com', password_hash=generate_password_hash('password123')),
            User(name='Jane Smith', email='jane@example.com', password_hash=generate_password_hash('password123')),
            User(name='Bob Wilson', email='bob@example.com', password_hash=generate_password_hash('password123'))
        ]
        db.session.add_all(users)
        db.session.commit()

        items = [
            Item(title='Modern Downtown Apartment', category='house', price=150, price_type='day',
                 location='New York, NY', description='2BR apartment in downtown Manhattan.', owner_id=1),
            Item(title='Tesla Model 3', category='vehicle', price=80, price_type='day',
                 location='Los Angeles, CA', description='Electric sedan with autopilot.', owner_id=1),
            Item(title='Luxury Sofa Set', category='furniture', price=25, price_type='week',
                 location='Chicago, IL', description='Premium leather sofa set.', owner_id=2)
        ]
        db.session.add_all(items)
        db.session.commit()

        reviews = [
            Review(item_id=1, user_id=2, rating=5, comment='Amazing apartment!'),
            Review(item_id=1, user_id=3, rating=4, comment='Very clean and comfortable.'),
            Review(item_id=2, user_id=2, rating=5, comment='Smooth ride!'),
        ]
        db.session.add_all(reviews)
        db.session.commit()

        print("Database initialized with seed data!")


# ------------------- Run -------------------
if __name__ == '__main__':
    init_db()
    app.run(debug=True, host='0.0.0.0', port=5000)
