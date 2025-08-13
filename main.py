import network
import socket
from time import sleep
from picozero import pico_temp_sensor, pico_led
import machine
import rp2
import sys
from time import sleep_ms

from PicoAirQuality import KitronikBME688, KitronikOLED

from prometheus_express import CollectorRegistry, Counter, Gauge, Router, Server



CREDENTIALS_PATH = 'credentials.txt'

def read_wifi_credentials(credentials_path = CREDENTIALS_PATH):
    print(f'reading credentials file {credentials_path}')
    with open(credentials_path, 'r') as f:
        print(f'opened file, reading ssid and password')
        
        ssid = f.readline().rstrip('\n')
        password = f.readline().rstrip('\n')
        
    #print(f'read {ssid}: {password}')
    return (ssid, password)

prometheus_port = 9100
ip = None
netmask = None
gateway = None
location = 'picoair'

def connect(ssid, password):
    global ip, netmask, gateway
    
    print(f'connecting to wifi.')
    
    #Connect to WLAN
    wlan = network.WLAN(network.WLAN.IF_STA)
    wlan.config(pm=network.WLAN.PM_NONE)
    
    try:
        wlan.disconnect()
        wlan.active(False)
    except OSError as e:
        print(f'error disconnecting wlan: {e}')
    
    print(f'connecting to wlan')
    wlan.active(True)
    wlan.connect(ssid, password)
    
    print(f'waiting for wlan.isconnected()')
    # Wait for connection
    while not wlan.isconnected():
        sleep_ms(100)
    
    print(f'connected.')

    ip, netmask, gateway, _ = wlan.ifconfig()
    print(f"Station IP configuration: {ip}/{netmask} -- {gateway}")
    

def start_http_server(port, address='0.0.0.0', depth=2, timeout=5.0):
    bind_address = (address, port)

    http_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    http_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    http_socket.setblocking(0)
    # lgtm [py/bind-socket-all-network-interfaces]

    http_socket.bind(bind_address)
    http_socket.listen(depth)

    try:
        http_socket.settimeout(timeout)
    except OSError as err:
        print('Unable to set socket timeout:', err)

    return Server(http_socket)

def bind(port):
    print('Binding server: {}:{}'.format(ip, port))

    return start_http_server(port)

def c_to_f(temp):
    return 9. / 5. * temp + 32.


def main():
    print(f'starting main.')
    ssid, password = read_wifi_credentials()
    
    
    bme688 = KitronikBME688()
    oled = KitronikOLED()
    
    try:
        oled.clear()
        oled.displayText(f'connecting to', 1)
        oled.displayText(f'{ssid}', 2)
        oled.show()
    except OSError as e:
        print(f'error with oled {e}')
    
    connect(ssid, password)

    bme688.setupGasSensor()
    bme688.calcBaselines()
    
    # setup Prometheus metrics
    registry = CollectorRegistry(namespace='prometheus_express')
    metric_c = Counter(
        'system_heartbeat',
        'system heartbeat counter',
        labels=['location'],
        registry=registry
    )
    metric_g = Gauge(
        'sensor_temperature',
        'temperature data from the sensors',
        labels=['location', 'sensor'],
        registry=registry
    )
    metric_pressure = Gauge(
        'sensor_pressure',
        'pressure data from the sensors',
        labels=['location', 'sensor'],
        registry=registry,
    )
    metric_humid = Gauge(
        'sensor_humidity',
        'humidity data from the sensors',
        labels=['location', 'sensor'],
        registry=registry,
    )
    metric_aqi = Gauge(
        'sensor_air_quality',
        'air quality score from sensors',
        labels=['location', 'sensor'],
        registry=registry,
    )
    metric_co2 = Gauge(
        'sensor_co2',
        'Carbon Dioxide reading from the sensors',
        labels=['location', 'sensor'],
        registry=registry,
    )

    
    router = Router()
    router.register('GET', '/metrics', registry.handler)
    server = False
    
    while not server:
        sleep_ms(1)
        server = bind(prometheus_port)
    
    while True:
        bme688.measureData()
        
        metric_c.labels(location).inc(1)
        metric_g.labels(location, 'bme688').set(bme688.readTemperature())
        metric_pressure.labels(location, 'bme688').set(bme688.readPressure())
        metric_humid.labels(location, 'bme688').set(bme688.readHumidity())
        metric_aqi.labels(location, 'bme688').set(bme688.getAirQualityScore())
        metric_co2.labels(location, 'bme688').set(bme688.readeCO2())
        
        try:	
            server.accept(router)
        except OSError as err:
            print('Error accepting request: {}'.format(err))
        except ValueError as err:
            print('Error parsing request: {}'.format(err))
        
        sleep_ms(100)
        
        oled.clear()
        oled.displayText(f"Temp: {c_to_f(bme688.readTemperature()):.2f}F", 1)
        oled.displayText(f"Pres: {bme688.readPressure():0d}Pa", 2)
        oled.displayText(f"Hum: {bme688.readHumidity():0d}%", 3)
        oled.displayText(f"IAQ: {bme688.getAirQualityScore():0d}", 4)
        oled.displayText(f"eCO2: {bme688.readeCO2():0d} ppm", 5)
        try:
            oled.show()
        except OSError as err:
            print('Error showing oled information: {}'.format(err))
            sleep_ms(100)
            oled.init_display()
            
        print(f"Temp: {c_to_f(bme688.readTemperature())}F")
        print(f"Pressure: {bme688.readPressure()} Pa")
        print(f"Humidity: {bme688.readHumidity()} %")
        print(f"IAQ: {bme688.getAirQualityScore()}")
        print(f"eCO2: {bme688.readeCO2()} ppm")
        sleep_ms(2500)
        
        
main()
