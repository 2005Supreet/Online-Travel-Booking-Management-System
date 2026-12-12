import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from mongoengine import connect
from models import User

connect(db='travel_booking_db', host='localhost', port=27017)

# Delete existing testuser if it exists
User.objects(username='testuser').delete()

user = User(
    username='testuser',
    email='testuser@example.com',
    role='user',
    phone_number='1234567890'
)
user.set_password('Test1234!')
user.save()

print("Successfully created testuser with password 'Test1234!'")
