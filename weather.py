import os
import openmeteo_requests
import pandas as pd
import requests_cache
import streamlit as st
from datetime import datetime
from datetime import timedelta
from geopy.geocoders import Nominatim
from google import genai
from google.genai import types
from google.genai.types import GenerateContentConfig
from retry_requests import retry


api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)
model_id = "gemini-2.0-flash"

geolocator = Nominatim(user_agent="JL-weather-app")

# --- Tool Functions ---
def get_weather_forecast(location, start_date, end_date):
    """Retrieves the hourly weather forecast for a specific location ifrom start_date to end_date."""
    print(f"--- Executing get_weather_forecast(location='{location}', timeframe='{start_date} - {end_date}') ---")
    try:
        location_data = geolocator.geocode(location)
        if location_data:
          # Setup the Open-Meteo API client with cache and retry on error
          cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
          retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
          openmeteo = openmeteo_requests.Client(session = retry_session)

          # Make sure all required weather variables are listed here
          # The order of variables in hourly or daily is important to assign them correctly below
          url = "https://api.open-meteo.com/v1/forecast"
          params = {
            "latitude": location_data.latitude,
            "longitude": location_data.longitude,
            "daily": ["temperature_2m_max", "temperature_2m_min", "rain_sum", "snowfall_sum"],
            "hourly": ["temperature_2m", "precipitation_probability", "precipitation", "wind_speed_10m", "visibility", "cloud_cover", "snowfall", "snow_depth", "showers", "visibility", "is_day"],
            "start_date": start_date,
            "end_date": end_date,
          }
          responses = openmeteo.weather_api(url, params=params)

          # Process first location. Add a for-loop for multiple locations or weather models
          response = responses[0]

          # Process hourly data. The order of variables needs to be the same as requested.
          hourly = response.Hourly()
          hourly_temperature_2m = hourly.Variables(0).ValuesAsNumpy().round(1)
          hourly_precipitation_probability = hourly.Variables(1).ValuesAsNumpy()
          hourly_precipitation = hourly.Variables(2).ValuesAsNumpy().round(1)
          hourly_wind_speed_10m = hourly.Variables(3).ValuesAsNumpy().round(1)
          hourly_visibility = hourly.Variables(4).ValuesAsNumpy()
          hourly_cloud_cover = hourly.Variables(5).ValuesAsNumpy()
          hourly_snowfall = hourly.Variables(6).ValuesAsNumpy().round(1)
          hourly_snow_depth = hourly.Variables(7).ValuesAsNumpy().round(1)
          hourly_showers = hourly.Variables(8).ValuesAsNumpy()
          hourly_visibility = hourly.Variables(9).ValuesAsNumpy()
          hourly_is_day = hourly.Variables(10).ValuesAsNumpy()

          hourly_data = {"date": pd.date_range(
            start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
            end = pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
            freq = pd.Timedelta(seconds = hourly.Interval()),
            inclusive = "left"
          )}

          hourly_data["temperature_2m"] = hourly_temperature_2m
          hourly_data["precipitation_probability"] = hourly_precipitation_probability
          hourly_data["precipitation[mm]"] = hourly_precipitation
          hourly_data["wind_speed_10m[km/h]"] = hourly_wind_speed_10m
          hourly_data["visibility[m]"] = hourly_visibility
          hourly_data["cloud_cover"] = hourly_cloud_cover
          hourly_data["snowfall[cm]"] = hourly_snowfall
          hourly_data["snow_depth[m]"] = hourly_snow_depth
          hourly_data["showers[mm]"] = hourly_showers
          hourly_data["visibility[m]"] = hourly_visibility
          hourly_data["is_day"] = hourly_is_day


          hourly_dataframe = pd.DataFrame(data = hourly_data)

          # Process daily data. The order of variables needs to be the same as requested.
          daily = response.Daily()
          daily_temperature_2m_max = daily.Variables(0).ValuesAsNumpy().round(1)
          daily_temperature_2m_min = daily.Variables(1).ValuesAsNumpy().round(1)
          daily_rain_sum = daily.Variables(2).ValuesAsNumpy().round(1)
          daily_snowfall_sum = daily.Variables(3).ValuesAsNumpy().round(1)


          daily_data = {"date": pd.date_range(
            start = pd.to_datetime(daily.Time(), unit = "s", utc = True),
            end = pd.to_datetime(daily.TimeEnd(), unit = "s", utc = True),
            freq = pd.Timedelta(seconds = daily.Interval()),
            inclusive = "left"
          )}

          daily_data["temperature_2m_max"] = daily_temperature_2m_max
          daily_data["temperature_2m_min"] = daily_temperature_2m_min
          daily_data["rain_sum[mm]"] = daily_rain_sum
          daily_data["snowfall_sum[cm]"] = daily_snowfall_sum

          daily_dataframe = pd.DataFrame(data = daily_data)
          return {"Daily data csv:": daily_dataframe.to_csv(), "Hourly data csv:": hourly_dataframe.to_csv()}
        else:
            return {"error": f"Location '{location}' not found"}
    except Exception as e:
        return {"error": str(e)}

def get_current_date():
    """Returns current date in 'YYYY-MM-DD' format. Use this for queries about 'today', 'now', 'presently'."""
    print("--- Executing get_current_date() ---")
    return datetime.today().strftime('%Y-%m-%d')

def calculate_date_offset(base_date, days=0, weeks=0):
    """
    Calculates a new date by applying an offset to a given base date.
    Use this after getting a base date (e.g., from get_current_date) to find a date in the future or past.
    """
    print(f"--- Executing calculate_date_offset(base_date='{base_date}', days={days}, weeks={weeks}) ---")
    start_date = datetime.strptime(base_date, '%Y-%m-%d')
    delta = timedelta(days=days, weeks=weeks)
    return (start_date + delta).strftime('%Y-%m-%d')

# --- Function Declarations for the Model ---
weather_function = {
    "name": "get_weather_forecast",
    "description": "Retrieves the weather forecast for a given location and a timeframe defined by start_date and end_date. Returns csv data daily temperature_2m_max,temperature_2m_min,rain_sum[mm],snowfall_sum[cm] and hourly temperature_2m,precipitation_probability,precipitation[mm],wind_speed_10m[km/h],cloud_cover,snowfall[cm],snow_depth[m],showers[mm],visibility[m],is_day.",
    "parameters": {
        "type": "object",
        "properties": {
            "location": {"type": "string", "description": "The city and state, e.g., San Francisco, CA"},
            "start_date": {"type": "string", "description": "Timeframe start date in 'YYYY-MM-DD' format."},
            "end_date": {"type": "string", "description": "Timeframe end date in 'YYYY-MM-DD' format."}
        },
        "required": ["location", "start_date", "end_date"]
    }
}

current_date_function = {
    "name": "get_current_date",
    "description": "Returns current date in 'YYYY-MM-DD' format. Use it when the user asks about 'today', 'now', 'currently' etc. Current date could be used as a base to calculate any date in the future.",
    "parameters": {"type": "object", "properties": {}}
}

date_offset_function = {
    "name": "calculate_date_offset",
    "description": "Calculates a date by applying an offset to a base date. Use this for relative queries like 'tomorrow' or 'next week' AFTER getting the current date.",
    "parameters": {
        "type": "object",
        "properties": {
            "base_date": {"type": "string", "description": "The starting date in 'YYYY-MM-DD' format."},
            "days": {"type": "integer", "description": "Number of days to add/subtract from the base date."},
            "weeks": {"type": "integer", "description": "Number of weeks to add/subtract from the base date."}
        },
        "required": ["base_date"]
    }
}

# --- Function Mapping ---
functions = {
    "get_weather_forecast": get_weather_forecast,
    "get_current_date": get_current_date,
    "calculate_date_offset": calculate_date_offset,
}

def call_function(function_name, **kwargs):
  return functions[function_name](**kwargs)

config = GenerateContentConfig(
  temperature=0.0,
  system_instruction="""Act as helpful weather assistant. Make use of functions declared in tools to give educated answers. 
    Do not ask the user for information that could be obtained using functions defined in tools. 
    Don't ask the user for permission to use the functions to obtain information. Respond in natural language and full sentences. 
    Do not only recite data, try to interpret them as well.
    Only answere questions on weather, end conversations on any other topic immiedetly.
    Assume, that questions for discussing "present" and "now" relate to today's date.""",
  tools=[{"function_declarations": [
    weather_function,
    current_date_function,
    date_offset_function
    ]}],
  )

def display_chat_history(container):
    """Displays the chat history from session state."""
    with container:
        if "messages" not in st.session_state:
            st.session_state["messages"] = []

        # Display history
        for msg in st.session_state.messages:
            role = msg.get("role", "user")
            if role == "tool":
                continue # Don't display tool messages

            display_role = "assistant"
            if role == "user":
                display_role = "user"
                
            display_text = ""
            for part in msg.get("parts", []):
                if "text" in part and part["text"]:
                    display_text += part["text"] + "\n"
            
            display_text = display_text.strip()
            
            if display_text:
                with st.chat_message(display_role):
                    st.markdown(display_text)

def handle_conversation_turn(prompt: str, chat_container, status_container):
    """Handles the multi-turn conversation"""
    if "messages" not in st.session_state:
        st.session_state.messages = []

    # Create contents from session state
    contents = [types.Content(**m) for m in st.session_state.messages]
    
    # Add new user prompt
    user_prompt_content = types.Content(role="user", parts=[types.Part(text=prompt)])
    st.session_state.messages.append(user_prompt_content.model_dump(exclude_none=True))
    contents.append(user_prompt_content)
    with chat_container:
        st.chat_message("user").write(prompt)

    while True:
        res = client.models.generate_content(
            model=model_id,
            config=config,
            contents=contents
        )
        
        model_response_content = res.candidates[0].content
        st.session_state.messages.append(model_response_content.model_dump(exclude_none=True))
        contents.append(model_response_content)
        
        model_response_parts = model_response_content.parts
        has_function_call = any(p.function_call for p in model_response_parts)

        if not has_function_call:
            response_text = "".join(part.text for part in model_response_parts if part.text)
            with chat_container:
                st.chat_message("model").markdown(response_text)
            break
        else:
            tool_response_parts = []
            for part in model_response_parts:
                if not part.function_call:
                    continue

                function_call = part.function_call
                function_name = function_call.name
                args = dict(function_call.args)

                with status_container.status(f"Executing tool: `{function_name}`", expanded=True) as status:
                    status.write("Arguments:")
                    status.json(args)
                    tool_result = call_function(function_name, **args)
                    status.write("Result:")
                    if isinstance(tool_result, dict):
                        status.json(tool_result)
                    else:
                        status.write(tool_result)
                    
                    tool_response_parts.append(types.Part.from_function_response(
                        name=function_name,
                        response={"result": tool_result},
                    ))
                    status.update(label=f"Tool `{function_name}` executed.", state="complete", expanded=False)
            
            tool_response_content = types.Content(role="tool", parts=tool_response_parts)
            st.session_state.messages.append(tool_response_content.model_dump(exclude_none=True))
            contents.append(tool_response_content)


def main():
    st.markdown(
        """
        <style>
        .title-banner {
            background: #020024;
            background: linear-gradient(90deg,rgba(2, 0, 36, 1) 0%, 
                                            rgba(9, 9, 121, 1) 30%, 
                                            rgba(0, 212, 255, 1) 100%);
            padding: 0 0;
            margin-bottom: 0rem;
            /* Negative margins to break out of the centered container */
            position: relative;
            left: 50%;
            right: 50%;
            margin-left: -50vw;
            margin-right: -50vw;
            width: 100vw;
        }
        .title-banner h1 {
            text-align: center; 
            color: white;
        }
        .title-banner h4 {
            text-align: center;
            color:white;
            margin-top:-0.75rem;
        }
        </style>
        """,
        unsafe_allow_html=True
    )


    chat_container = st.container()
    tool_status_container = st.sidebar.container()

    with tool_status_container:
        st.markdown(
            """
            <div class="title-banner">
                <h1>🌦️ Weather App</h1>
                <h4 >Talk to your weather!</h4>
            </div>
            """,
            unsafe_allow_html=True
        )
        st.markdown("## Tools Status")

    display_chat_history(chat_container)

    prompt = st.chat_input()
    if prompt:
        handle_conversation_turn(prompt, chat_container, tool_status_container)

if __name__ == '__main__':
    main()