from mongoengine import connect, Document, StringField
import sys

try:
    connect(db='travel_booking_db', host='localhost', port=27017, serverSelectionTimeoutMS=2000)
    class Test(Document):
        name = StringField()
    Test.objects.count()
    print("SUCCESS: Connected to MongoDB")
except Exception as e:
    print(f"FAILURE: {e}")
    sys.exit(1)
