from mongoengine import Document, StringField, IntField, FloatField, ReferenceField, DateTimeField, ListField, DictField
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

class User(Document, UserMixin):
    username = StringField(max_length=150, unique=True, required=True)
    email = StringField(max_length=150, unique=True, required=True)
    password_hash = StringField(max_length=200, required=True)
    role = StringField(max_length=50, default='user') # 'user' or 'admin'
    phone_number = StringField(max_length=20)
    otp = StringField(max_length=10)
    otp_expiry = DateTimeField()

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class Bus(Document):
    name = StringField(max_length=150, required=True)
    vehicle_number = StringField(max_length=50, default="Unassigned")
    type = StringField(max_length=50, required=True) # AC, Non-AC, Sleeper
    total_seats = IntField(required=True)
    layout = StringField(max_length=50, default='2+2') # 2+2, 2+1, 1+1

class Route(Document):
    bus = ReferenceField(Bus, reverse_delete_rule=2) # CASCADE
    source = StringField(max_length=100, required=True)
    destination = StringField(max_length=100, required=True)
    sub_stations = StringField(max_length=500, default="") # comma separated sub stations
    date = StringField(max_length=50, required=True)
    time = StringField(max_length=50, default="N/A")
    destination_time = StringField(max_length=50, default="N/A")
    duration = StringField(max_length=50, default="N/A")
    price = FloatField(required=True)
    boarding_points = StringField(max_length=1000, default="") # comma separated
    dropping_points = StringField(max_length=1000, default="") # comma separated
    
    @property
    def parsed_sub_stations(self):
        stations = []
        if self.sub_stations:
            for s in self.sub_stations.split(','):
                s = s.strip()
                if not s: continue
                parts = s.split(':')
                if len(parts) >= 3:
                    name, price_str, time = parts[0], parts[1], parts[2]
                    try:
                        price = float(price_str.strip())
                    except ValueError:
                        price = self.price
                    stations.append({'name': name.strip(), 'price': price, 'time': time.strip()})
                elif len(parts) == 2:
                    name, price_str = parts[0], parts[1]
                    try:
                        price = float(price_str.strip())
                    except ValueError:
                        price = self.price
                    stations.append({'name': name.strip(), 'price': price, 'time': 'N/A'})
                else:
                    stations.append({'name': s, 'price': self.price, 'time': 'N/A'})
        return stations
        
    def get_price_for_boarding(self, boarding_point):
        if not boarding_point or boarding_point.lower() == self.source.lower():
            return self.price
        for station in self.parsed_sub_stations:
            if station['name'].lower() == boarding_point.lower():
                return station['price']
        return self.price

    def get_boarding_details(self, search_query):
        if not search_query:
            return self.source, self.price
        if search_query.lower() in self.source.lower():
            return self.source, self.price
        for station in self.parsed_sub_stations:
            if search_query.lower() in station['name'].lower():
                return station['name'], station['price']
        return self.source, self.price

class Booking(Document):
    user = ReferenceField(User, reverse_delete_rule=2) # CASCADE
    route = ReferenceField(Route, reverse_delete_rule=2) # CASCADE
    boarding_point = StringField(max_length=100)
    dropping_point = StringField(max_length=100)
    seats = StringField(max_length=200, required=True) # comma separated seat numbers
    total_price = FloatField(required=True)
    status = StringField(max_length=50, default='Pending') # Pending, Confirmed, Failed, Cancelled
    transaction_id = StringField(max_length=100)
    payment_method = StringField(max_length=50)
    created_at = DateTimeField(default=datetime.utcnow)
    
    @property
    def seat_list(self):
        return [s.strip() for s in self.seats.split(',') if s.strip()]

class PaymentSettings(Document):
    meta = {'strict': False}
    upi_id = StringField(max_length=150, default="admin@upi")


class PopularDestination(Document):
    name = StringField(max_length=150, required=True)
    places = StringField(max_length=500, required=True)
    speciality = StringField(max_length=200, required=True)
    duration = StringField(max_length=100, default="1 Day")
    inclusions = StringField(max_length=500, default="AC Bus, Tour Guide")
    description = StringField(max_length=1000, default="")
    package_price = FloatField(required=True)
    image_url = StringField(max_length=500, required=True)
    linked_bus = ReferenceField(Bus, reverse_delete_rule=2)

class ContactMessage(Document):
    name = StringField(max_length=150, required=True)
    email = StringField(max_length=150, required=True)
    subject = StringField(max_length=200, required=True)
    message = StringField(max_length=1000, required=True)
    created_at = DateTimeField(default=datetime.utcnow)

class Parcel(Document):
    user = ReferenceField(User, reverse_delete_rule=2)
    route = ReferenceField(Route, reverse_delete_rule=2)
    tracking_id = StringField(max_length=100, unique=True)
    sender_name = StringField(max_length=150, required=True)
    sender_phone = StringField(max_length=20, required=True)
    receiver_name = StringField(max_length=150, required=True)
    receiver_phone = StringField(max_length=20, required=True)
    pickup_address = StringField(max_length=500, required=True)
    delivery_address = StringField(max_length=500, required=True)
    parcel_weight = StringField(max_length=50) # e.g. "5kg"
    parcel_description = StringField(max_length=500)
    service_type = StringField(max_length=50, default='Standard') # Standard, Express, Priority
    status = StringField(max_length=50, default='Pending') # Pending, In Transit, Delivered, Cancelled
    total_price = FloatField(default=0.0)
    payment_status = StringField(max_length=50, default='Pending') # Pending, Paid, Failed
    payment_method = StringField(max_length=50)
    transaction_id = StringField(max_length=100)
    history = ListField(DictField()) # List of {status: ..., message: ..., timestamp: ...}
    created_at = DateTimeField(default=datetime.utcnow)



