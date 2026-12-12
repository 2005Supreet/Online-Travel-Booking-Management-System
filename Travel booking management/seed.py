import sys
import os
sys.path.append(os.getcwd())

from models import *
from mongoengine import connect

connect(db='travel_booking_db', host='localhost', port=27017)

destinations = [
    {
        'name': 'Char Dham Yatra',
        'places': 'Kedarnath, Badrinath, Gangotri, Yamunotri',
        'speciality': 'The Sacred Himalayan Journey',
        'package_price': 15000.00,
        'image_url': 'https://images.unsplash.com/photo-1626621332616-240a5a6797cc?q=80&w=1000&auto=format&fit=crop'
    },
    {
        'name': 'Krishna Circuit',
        'places': 'Vrindavan, Dwarka, Barsana, Mathura',
        'speciality': 'Experience the life of Lord Krishna',
        'package_price': 8500.00,
        'image_url': 'https://images.unsplash.com/photo-1590050751965-985e5052da70?q=80&w=1000&auto=format&fit=crop'
    },
    {
        'name': 'Ayodhya',
        'places': 'Ram Janmabhoomi, Hanuman Garhi, Saryu River',
        'speciality': 'The Divine Birthplace of Lord Ram',
        'package_price': 5000.00,
        'image_url': 'https://images.unsplash.com/photo-1620138546344-7b2c38516fc5?q=80&w=1000&auto=format&fit=crop'
    },
    {
        'name': 'Rameswaram',
        'places': 'Ramanathaswamy Temple, Dhanushkodi, Agnitheertham',
        'speciality': 'The Holy Island of South India',
        'package_price': 12000.00,
        'image_url': 'https://images.unsplash.com/photo-1600085816390-34a873832c3f?q=80&w=1000&auto=format&fit=crop'
    }
]

PopularDestination.objects.delete()
for d in destinations:
    PopularDestination(**d).save()
print('Seeded destinations!')
