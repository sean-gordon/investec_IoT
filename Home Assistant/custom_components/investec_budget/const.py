"""Constants for the Investec Display integration."""
from datetime import timedelta

DOMAIN = "investec_budget"

CONF_CLIENT_ID = "client_id"
CONF_CLIENT_SECRET = "client_secret"
CONF_API_KEY = "api_key"
CONF_SANDBOX = "sandbox"
CONF_ACCOUNTS = "accounts"
CONF_PAYDAY = "payday"
CONF_WEEKEND_SHIFT = "weekend_shift"
CONF_TEMPLATE = "template"
CONF_CUSTOM_VARIABLES = "custom_variables"
CONF_SCREENS = "screens"                  # Up to 10 {"name", "template"}; the button can cycle them
CONF_BUTTON_MODE = "button_mode"          # BUTTON_MODE_OFF or BUTTON_MODE_CYCLE
CONF_BUTTON_ENTITY = "button_entity"      # The display's physical button (binary_sensor)
CONF_SCREEN_SWITCH = "screen_switch"      # The display's Screen on/off switch
CONF_BUTTON_CONTROL_SWITCH = "button_control_switch"  # Firmware switch: button turns the screen off

BUTTON_MODE_OFF = "screen_off"
BUTTON_MODE_CYCLE = "cycle"
MAX_SCREENS = 10
DEFAULT_BUTTON_ENTITY = "binary_sensor.investec_outlook_button"
DEFAULT_SCREEN_SWITCH = "switch.investec_outlook_screen"
DEFAULT_BUTTON_CONTROL_SWITCH = "switch.investec_outlook_button_controls_screen"

PROD_BASE = "https://openapi.investec.com"
SANDBOX_BASE = "https://openapisandbox.investec.com"

DEFAULT_PAYDAY = 25
DEFAULT_SCAN_INTERVAL = timedelta(minutes=10)
DEFAULT_TEST_BALANCE = 10000.0

# Default display script: today's spend as a % of a daily budget
# (balance at the start of today divided by days left until payday).
DEFAULT_TEMPLATE = """{% set start_of_day = balance + spent_today %}
{% set daily_budget = start_of_day / days_to_payday %}
{% if daily_budget > 0 %}{{ (spent_today / daily_budget * 100) | round | int }}{% else %}0{% endif %}"""

# Debits with these transaction types move money between your own accounts,
# so spent_today / spent_cycle leave them out. Raw transactions keep them.
EXCLUDED_TRANSACTION_TYPES = {"Transfers"}
