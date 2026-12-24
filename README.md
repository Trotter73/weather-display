# Display Weather 2025

Building on the work of Josh Sanz, Display Weather 2025 takes his excellent work and adds some extra functionality that I thought would be useful.

# Eye candy and the web page -
Animated weather, text coloured by temperature, transitions between items, a Christmas tree, fireworks and a pumpkin at the right times of year, and a graph of the next 24 hours.

Open `http://<the Pi's address>:8080/` from a phone or computer on your network to set -

* **When** it is on: always, never, or during up to four active periods a day. This replaces using cron to start and stop it.
* **Brightness**, and a dimmer level for night time, either from sunset to sunrise or between two times.
* **Look**: each bit of eye candy can be turned on or off. The "Original look" button puts everything back to how it was before, and "All the eye candy" turns it all on.
* **Try one out**: play any of the animations straight away, rather than waiting for it to snow.

Changes happen straight away and are saved in `settings.json`. The page has no password, so only use it on your home network and don't open the port to the internet. Use `--port 8000` to change the port, or `--no-web` to not have the page at all.

In the graph each bar is 3 hours, starting from now. The height is the temperature, blue means rain or snow is likely, and darker bars are at night.

# Your API key and location -
Rather than editing `display-weather-2025.py`, put your own values in a file called `my_settings.py` next to it. They replace the ones in the script, and git ignores the file, so your key stays private and updates don't overwrite it.

```python
api_key = "your key"
latitude = 51
longitude = 0
```

Anything else from the top of the script can go in there too, such as `FONT`, `news_feed` or `wind_units`.

# What's added -
The weather display section now includes the wind direction.

Current sunrise and sunset times are displayed.

Current moon phase is displayed.

Current date and time are displayed.

The latest article from an RSS feed of your choice is displayed.

Some additional checks for missing modules.

Some detection to prevent the script from dying if there isn't a net connection. 

# What's changed -
I changed the script to use latitude & longitude rather than city ID for no other reason other than that I use them elsewhere....

Now runs until you kill it, rather than exiting after 2 hours.

font.getsize is being depreciated so changed to font.getbox, not a drop in replacement unfortunately.

A lot of the comments were removed, simply because it made my hacking easier, sorry....

Ranges used to determine the weather icons (get_icon function), not used ranges like this before so was playing.

Probably other stuff as well...

# Requirements - 
The following python modules are needed on top of what was required originally...

feedparser <- Grabs the RSS feed and does a lot of the hard work there.

portolan   <- Changes degrees to compass points, nicer to read.


# Other stuff -
The display is switched off when the script is stopped, including when it is run as a service. hatoff.py is still there if you are ever left with the lights on.

Moon phase Code by Sean B. Palmer, http://inamidst.com/code/ , huge thanks.

I found some fonts are hard to read, during my limited messing about I found Roboto-Medium.ttf seemed to be the cleanest.

# Todo -
Maybe migrate to using the PyOWM module and V3.0 or OneCall ?

I did think adding a quote of the day RSS feed in as well or maybe an exchange rate, but thought I was stretching the readability as it was...…

Moon phase icons rather than the text? If anyone has some nice free icons I would give it a go. 

----------------------------------------------------------------------------------------------------------------------------------------------------------------

# weather-display
Weather display using a Raspberry Pi and Pimoroni Unicorn Hat HD

## Requirements
Hardware:
- Raspberry Pi (I used a Raspberry Pi 4)
- [Pimoroni Unicorn Hat HD](https://shop.pimoroni.com/products/unicorn-hat-hd)

Software:
- Python 3.x
  - dateutil
  - Pillow
  - [unicornhathd](https://github.com/pimoroni/unicorn-hat-hd)
  - requests
- [OpenWeather API Key](https://openweathermap.org/api)

## Running
First, add your OpenWeather API key to the file. Then, run as

```sh
$ python3 display-weather.py
```

Or, edit your crontab to start it up every morning. It will run for two hours then quit.

```sh
# crontab -e
```
```
# [...]
# m h  dom mon dow  command
  0 7  *   *   *    /usr/bin/python3 /path/to/display-weather.py
```
