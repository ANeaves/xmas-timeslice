"""Module for the Camera Class, which connects to a single camera via HTTP for config and image copying."""

import logging
import time
from ipaddress import ip_address
from os import path as osPath
from typing import Any
from tornado.ioloop import PeriodicCallback

import requests


class CameraError(Exception):
    """Exception class for Camera errors."""

    pass


STATUS_KEYS = [
    "state",
    "ip",
    "error",
    "missed",
    "shot_id",
    "size",
    "width",
    "height",
    "uptime_ms",
]


class Camera:
    """Camera Class, to handle connection to the individual ESP32 Cameras."""

    def __init__(
        self,
        num=1,
        base_ip="192.168.4",
        # image_dir="test/images",
        admin_pass="change-me-ota",
    ):
        """Initialise the Camera object."""
        self.number = num
        ip = ".".join([base_ip, str(self.number + 10)])
        self.request_handle = RequestHandler(ip, admin_pass)
        self._shot_status = {"state": "disconnected"}
        self.old_shot_id = 0
        self._idle_s = -1
        self.exposure_locked = False
        self.update_interval = 1
        # self.image_dir = image_dir

        self.callbacks = {
            "capture": PeriodicCallback(self.checkCaptureCallback, 500, jitter=0.1),
            "arm": PeriodicCallback(self.checkArmedCallback, 500, jitter=0.1)
        }

    def cleanup(self):
        """Disarm the cameras, cleanup the request handler."""
        # self.disarm()
        self.request_handle.cleanup()
        for callback in self.callbacks.values():
            callback.stop()

    def get_shot_status(self):
        """Read the Shot Status Dict from the camera via HTTP."""
        try:
            logging.debug(f"Camera {self.number} attempting read of Shot Status")
            response = self.request_handle.get("shot_status")
            self._shot_status = {
                k: v for k, v in response.items() if k in STATUS_KEYS
            }
            self.exposure_locked = response.get("locked", False)
            self.old_shot_id = self._shot_status.get("shot_id", 0)
        except CameraError:
            # assume an error here means the camera isn't connected to the wifi
            self._shot_status = {"state": "disconnected"}

    def start_capture_callback(self):
        """Start the Capture checking callback look."""
        logging.debug(f"Camera {self.number} starting capture monitoring callback")
        # self.old_shot_id = self._shot_status.get("shot_id", 0)
        self.callbacks["capture"].start()

    def checkCaptureCallback(self):
        """Periodic Callback to read the camera's status after an image capture."""
        # logging.debug(f"Camera {self.number} checking Capture Status")
        # old_shot_id = self._shot_status.get("shot_id", 0)
        self.get_shot_status()
        new_shot_id = self._shot_status.get("shot_id", 0)
        logging.debug(f"Camera {self.number} old shot ID: {self.old_shot_id} vs new shot ID: {new_shot_id}. Status: {self._shot_status.get("state")}")
        if new_shot_id > self.old_shot_id or self._shot_status.get("state", "capturing") != "capturing":
            logging.debug("Image Capture Complete")
            self.old_shot_id = new_shot_id
            self.callbacks["capture"].stop()

    def checkArmedCallback(self):
        """Periodic callback to read the status when arming the camera."""
        # old_status = self._shot_status.get("state", "disconnected")
        self.get_shot_status()
        new_status = self._shot_status.get("state", "disconnected")
        if new_status == "armed":
            logging.debug("Camera Armed")
            self.callbacks["arm"].stop()

    @property
    def shot_status(self):
        """Status of the Camera and the shot taken."""
        if self._shot_status.get("state", "disconnected") == "disconnected":
            self.get_shot_status()
        return self._shot_status

    @property
    def idle_s(self):
        """Number of seconds the camera is idle before automatically disarming."""
        if self._idle_s < 0:
            try:
                self._idle_s = 0
            except CameraError:
                self._idle_s = -1
        return self._idle_s

    def arm(self, arm: bool):
        """Arm or disarm the Camera."""
        if arm:
            response = self.request_handle.post("arm", None)
            self.callbacks["arm"].start()
        else:
            response = self.request_handle.post("disarm", None)
        self._shot_status = {k: v for k, v in response.items() if k in STATUS_KEYS}

    def lock_exposure(self, lock: bool):
        """Lock or unlock the exposure, white balance, and gain settings."""
        if lock:
            response = self.request_handle.post("lock", None)
        else:
            response = self.request_handle.post("unlock", None)
        self.exposure_locked = response.get("locked", False)

        self._shot_status = {k: v for k, v in response.items() if k in STATUS_KEYS}

    def trigger(self):
        """Trigger the camera to take a picture using the software trigger."""
        logging.debug(f"Camera {self.number} triggererd to take an image")
        response = self.request_handle.post("trigger", None)
        self._shot_status = {k: v for k, v in response.items() if k in STATUS_KEYS}
        self.start_capture_callback()

    def get_image(self):
        """Get the image from the buffer."""
        response: bytes = self.request_handle.get("shot", timeout=None, type="image")
        return response

    def set_config(self, config: dict[str, Any]):
        """Set the config of the firmware. This will cause the ESP32 to reboot."""
        self.request_handle.patch("config", config)
        # Set idle_s to negative so it has to get it from config again
        self._idle_s = -1


class RequestHandler:
    """Request handling class, to simplify the GET/PUT/POST requests to a camerea API."""

    def __init__(self, ip: str, admin_pass: str):
        """Create the request session for this IP Addr."""
        self.addr = ip_address(ip)
        self.session = requests.Session()
        self.session.headers.update({"X-Auth": admin_pass})

    def get(self, path: str, timeout=5, type="json") -> dict[str, Any] | bytes:
        """Do a get request, returning the json dict of the response."""
        try:
            fullpath = f"http://{osPath.join(self.addr.compressed, path)}"
            # logging.debug(f"GET request at addr {fullpath}")
            response = self.session.get(fullpath, timeout=timeout)
            response.raise_for_status()
            match type:
                case "json":
                    return response.json()
                case "image" | "bytes" | _:
                    return response.content

        except requests.exceptions.RequestException as error:
            logging.error("Error Occured during GET Request")
            # Map the various requests exception types to the appropriate status code
            if isinstance(error, requests.exceptions.ConnectionError):
                logging.error(f"Connection Error: {error}")
                raise CameraError(
                    f"Connection Error for addr {fullpath}. Check power to device"
                )
            elif isinstance(error, requests.exceptions.Timeout):
                logging.error("Timeout Error")
                raise CameraError(
                    f"Timeout trying to GET from {fullpath}, timeout: {timeout}"
                )
            elif isinstance(error.response, requests.Response):
                err_response: dict = error.response.json()
                if "error" in err_response.keys():
                    err_response = err_response["error"]
            else:
                err_response = error
            logging.error(f"Unknown Error: {err_response}")
            raise CameraError(f"Unknown Error: {err_response}")

    def post(self, path: str, data, timeout=5) -> dict[str, Any]:
        """Do a Put request with the provided data."""
        try:
            fullpath = f"http://{osPath.join(self.addr.compressed, path)}"
            # logging.debug(f"POST request at addr {fullpath}")
            response = self.session.post(fullpath, data, timeout=timeout)

            response.raise_for_status()

            return response.json()

        except requests.exceptions.RequestException as error:
            logging.error("Error during PUT request")
            if isinstance(error, requests.exceptions.ConnectionError):
                logging.error("Connection Error")
                raise CameraError(
                    f"Connection Error for addr {fullpath}. Check power to device"
                )
            elif isinstance(error, requests.exceptions.Timeout):
                logging.error("Timeout Error")
                raise CameraError(
                    f"Timeout trying to POST to {fullpath}, timeout: {timeout}"
                )
            elif isinstance(error.response, requests.Response):
                err_response: dict = error.response.json()
                if "error" in err_response.keys():
                    err_response = err_response["error"]
            else:
                err_response = error
            raise CameraError(f"Unknown Error: {err_response}")

    def patch(self, path: str, data: dict[str, Any], timeout=5):
        """Do a Patch request with the provided data. Translate the dict to the urlencoded body for the patch."""
        try:
            fullpath = f"http://{osPath.join(self.addr.compressed, path)}"
            # logging.debug(f"PATCH request at addr {fullpath}")
            response = self.session.patch(fullpath, data, timeout=timeout)
            response.raise_for_status()

            return response.json()

        except requests.exceptions.RequestException as error:
            logging.error("Error during PATCH request")
            if isinstance(error, requests.exceptions.ConnectionError):
                logging.error("Connection Error")
                raise CameraError(
                    f"Connection Error for addr {fullpath}. Check power to device"
                )
            elif isinstance(error, requests.exceptions.Timeout):
                logging.error("Timeout Error")
                raise CameraError(
                    f"Timeout trying to PATCH to {fullpath}, timeout: {timeout}"
                )
            elif isinstance(error.response, requests.Response):
                err_response: dict = error.response.json()
                if "error" in err_response.keys():
                    err_response = err_response["error"]
            else:
                err_response = error
            raise CameraError(f"Unknown Error: {err_response}")

    def cleanup(self):
        """Shutdown HTTP session."""
        self.session.close()
        pass
