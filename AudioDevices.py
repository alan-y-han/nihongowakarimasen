from dataclasses import dataclass
from typing import List

import pyaudio


@dataclass
class InputDevice:
    index: int
    name: str
    hostApi: str
    defaultSampleRate: int
    isDefault: bool = False


def listInputDevices() -> List[InputDevice]:
    p = pyaudio.PyAudio()
    try:
        try:
            defaultIndex = p.get_default_input_device_info()["index"]
        except OSError: # no default input device
            defaultIndex = None

        devices = []
        for i in range(p.get_device_count()):
            info = p.get_device_info_by_index(i)
            if info["maxInputChannels"] <= 0:
                continue # output-only device
            devices.append(InputDevice(
                index=i,
                name=info["name"],
                hostApi=p.get_host_api_info_by_index(info["hostApi"])["name"],
                defaultSampleRate=int(info["defaultSampleRate"]),
                isDefault=(i == defaultIndex),
            ))
        return devices
    finally:
        p.terminate()


def resolveDevice(spec: str) -> InputDevice:
    """spec is either a device index ("21") or part of the device name ("CABLE Output")"""
    devices = listInputDevices()

    if spec.isdigit():
        for device in devices:
            if device.index == int(spec):
                return device
        raise ValueError(f"No input device with index {spec}. Use --list-devices to see options.")

    matches = [d for d in devices if spec.lower() in d.name.lower()]
    if not matches:
        raise ValueError(f'No input device matching "{spec}". Use --list-devices to see options.')
    # Windows lists the same device once per host API (MME, DirectSound, WASAPI...),
    # so prefer the Windows default, then the shortest name
    matches.sort(key=lambda d: (not d.isDefault, len(d.name)))
    return matches[0]


def printDevices():
    print("Input (recording) devices:")
    for device in listInputDevices():
        marker = " [default]" if device.isDefault else ""
        print(f"  {device.index}: {device.name} ({device.hostApi}, {device.defaultSampleRate} Hz){marker}")


def pickDeviceInteractive() -> InputDevice:
    devices = listInputDevices()
    if not devices:
        raise RuntimeError("No input (recording) devices found.")

    print("\nSelect an audio input device:")
    for i, device in enumerate(devices, start=1):
        marker = " [default]" if device.isDefault else ""
        print(f"  {i}. [{device.index}] {device.name}{marker}")

    defaultChoice = next((i for i, d in enumerate(devices, start=1) if d.isDefault), 1)
    while True:
        choice = input(f"Device number [{defaultChoice}]: ").strip()
        if choice == "":
            return devices[defaultChoice - 1]
        if choice.isdigit() and 1 <= int(choice) <= len(devices):
            return devices[int(choice) - 1]
        print("Enter a number from the list.")
