"""Constants for Időkép."""

from datetime import timedelta
from logging import Logger, getLogger

LOGGER: Logger = getLogger(__package__)

NAME = "Időkép"
DOMAIN = "idokep_hu"
# Entity IDs and the map source don't follow the domain: existing dashboards use them.
OBJECT_ID_PREFIX = "idokep"
ATTRIBUTION = "Adatforrás: Időkép (https://www.idokep.hu/)"

CONF_LOCATION = "location"
# The entry of the earlier version ("idokep") while its takeover is unfinished.
CONF_TAKEOVER_FROM = "takeover_from"

# A weather station of an Időkép user is a subentry of a location.
SUBENTRY_STATION = "station"
CONF_USER = "user"
# Position of the station (from 1) when several measure the same value.
CONF_PRIORITY = "priority"

# The current weather and the alerts are polled every cycle, the forecast less often.
UPDATE_INTERVAL = timedelta(minutes=15)
# The map data changes all the time and may be cached for 5 minutes.
OBSERVATION_UPDATE_INTERVAL = timedelta(minutes=5)
STATION_UPDATE_INTERVAL = timedelta(minutes=10)
# The rain of the next hour changes minute by minute and may be cached for 5 minutes.
NOWCAST_UPDATE_INTERVAL = timedelta(minutes=5)
# The rain forecast answers with zeros where it has no data, so it is only asked
# around Hungary: latitudes and longitudes of a box that holds the country.
NOWCAST_LATITUDES = (45.7, 48.6)
NOWCAST_LONGITUDES = (16.1, 22.9)
FORECAST_REFRESH_INTERVAL = timedelta(minutes=30)
# Időkép renews the hours on the hour, its API may serve the old ones 5 minutes longer.
FORECAST_RENEWAL_DELAY = timedelta(minutes=6)
# Older forecasts are dropped rather than shown.
HOURLY_MAX_AGE = timedelta(hours=1)
DAILY_MAX_AGE = timedelta(hours=26)

# The radar is only downloaded while it is viewed; Időkép renews it every 5 minutes.
# Időkép squeezes the still image; the video shows the same area undistorted.
RADAR_SQUEEZED_SIZE = (840, 626)
RADAR_SIZE = (970, 648)
RADAR_REFRESH_INTERVAL = timedelta(minutes=5)
RADAR_MAX_AGE = timedelta(minutes=30)
RADAR_FRAMES_PER_SECOND = 5

DEFAULT_OBSERVATION_RADIUS = 80_000
