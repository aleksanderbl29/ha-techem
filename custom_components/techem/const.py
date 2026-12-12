"""Constants for Techem integration."""
from datetime import timedelta

DOMAIN = "techem"

CONF_COUNTRY = "country"
CONF_TENANCY_ID = "tenancy_id"
CONF_REFRESH_TOKEN = "refresh_token"
CONF_STORE_PASSWORD = "store_password"
# GraphQL object ID of entries created before 2.0, kept to preserve their entity IDs.
CONF_OBJECT_ID = "object_id"

UPDATE_INTERVAL = timedelta(hours=1)

COUNTRIES = {
    "dk": {
        "name": "Denmark",
        "url": "https://techemadmin.dk/analytics/graphql",
        "referer": "https://beboer.techemadmin.dk/"
    },
    "no": {
        "name": "Norway", 
        "url": "https://techemadmin.no/analytics/graphql",
        "referer": "https://beboer.techemadmin.no/"
    }
}

# Sensor types
SENSOR_TYPE_ENERGY = "energy"
SENSOR_TYPE_WATER = "water"
SENSOR_TYPE_HEAT = "heat"

# Units  
UNIT_HCA = "enh"  # Heat cost allocator units (enheder)
