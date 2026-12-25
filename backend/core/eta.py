from geopy.distance import geodesic

CITY_CENTRES = {
    "Bengaluru": (12.968, 77.5871),
    "Mumbai": (19.059, 72.8782),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Pune": (18.5116, 73.8745),
    "Chennai": (13.0689, 80.2747)
}

# Measuring the rider will travel at 30km/h and so a km in 2 minutes
def travel_minutes(city, lat, long):
    coord_1 = (lat, long)
    distance = geodesic(coord_1, CITY_CENTRES[city]).km
    return round(5 + 2 * distance)
