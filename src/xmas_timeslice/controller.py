"""Controller Module for Xmas Timeslice."""

import logging
from typing import Literal
import cv2
import numpy as np
from os import path
from odin_control.adapters.parameter_tree import ParameterTree, ParameterTreeError
from odin_control.adapters.base_controller import BaseController, BaseError
from tornado.ioloop import PeriodicCallback, IOLoop
import gpiozero

from xmas_timeslice.camera import Camera, CameraError

controller_state = Literal["init", "capturing", "downloading", "compiling", "ready"]

class XmasTimesliceError(BaseError):
    """Simple exception class to wrap lower-level exceptions."""


class XmasTimesliceController(BaseController):
    """Controller class for Xmas Timeslice."""

    NUM_CAMERAS = 8
    FRAMERATE = 8


    def __init__(self, options: dict[str, str]):
        """Initialize the controller with configuration options.

        :param options: Dictionary containing configuration options for the controller.
        """
        self.options = options

        camera_base_ip = options.get("base_ip", "192.168.4")
        camera_admin_password = options.get("admin_pass", "change-me-ota")
        self.image_dir = options.get("image_dir", "test/images")

        self.state: controller_state = "init"
        self.state_num = 0

        self.images: list[bytes] = [None] * self.NUM_CAMERAS
        self.image_downloaded = [0] * self.NUM_CAMERAS

        self.videoCaptureCallback = PeriodicCallback(self.monitorVideoCaptureCallback, 200)
        self.downloadCallback = PeriodicCallback(self.downloadImagesCallback, 10)

        self.download_error_number = 0
        self.max_download_error = 5

        self.cameras = [
            Camera(
                num=i,
                base_ip=camera_base_ip,
                # image_dir=self.image_dir,
                admin_pass=camera_admin_password,
            )
            for i in range(self.NUM_CAMERAS)
        ]

        # GPIO pin instances.
        self.trigger_pin = gpiozero.DigitalOutputDevice(pin=14, active_high=True, initial_value=False)
        """Pin that triggers all cameras to take an image. Activates on a rising edge, so pulse high then low to trigger capture"""
        self.button = gpiozero.Button(15, hold_time=0.5)
        """The button in the center of the cameras. when globe is placed, we should trigger an image capture"""

        # Setup Trigger when button is pressed (using hold for debounce reasons?)
        # todo: I hope this works outside of a callback? Not sure how it monitors
        self.button.when_held = self.trigger_all

        self.trigger_pin.off()

        tree = {
            "cams": {
                f"camera_{camera.number}": {
                    "status": (lambda cam=camera: cam.shot_status, None),
                    "control": {
                        "arm": (
                            lambda cam=camera: (
                                cam.shot_status.get("state", "disconnected")
                                in ["armed", "arming", "capturing"]
                            ),
                            lambda v, cam=camera: cam.arm(v),
                            {"description": "Arm or disarm the camera"},
                        ),
                        "auto_disarm": (
                            lambda cam=camera: cam.idle_s,
                            lambda v, cam=camera: cam.set_config({"idle_s": v}),
                            {
                                "description": "Number of seconds the camera remains Armed. 0 will disable the auto-disarm functionality. Setting this value will reboot the camera to take effect."
                            },
                        ),
                        "flip_vertical": (
                            None,
                            lambda v, cam=camera: cam.set_config({"vflip": int(v)})
                        ),
                        "exposure_lock": (
                            lambda cam=camera: cam.exposure_locked,
                            lambda v, cam=camera: cam.lock_exposure(v),
                            {
                                "description": "Lock or unlock the camera's Exposue, White Balance, and Gain. This can speed up camera arming."
                            },
                        ),
                        "trigger": (
                            None,
                            lambda _, cam=camera: cam.trigger(),
                            {
                                "description": "Use the software trigger to take an image."
                            },
                        ),
                    },
                }
                for camera in self.cameras
            },
            "control": {
                "state": (
                    lambda: self.state,
                    None,
                    {"description": "Current state of the Adapter"}
                ),
                "state_num": (
                    lambda: self.state_num,
                    None,
                    {"description": "Which camera are we currently looking at."}
                ),
                "arm_all": (
                    lambda: all(
                        [
                            cam.shot_status.get("state", "disconnected")
                            in ["armed", "arming", "capturing"]
                            for cam in self.cameras
                        ]
                    ),
                    self.arm_all,
                    {"description": "Arm or disarm all the connected cameras"},
                ),
                "lock_all": (
                    lambda: all([cam.exposure_locked for cam in self.cameras]),
                    self.lock_all,
                    {"description": "Lock or unlock all the camera exposures"},
                ),
                "trigger_all": (
                    None,
                    lambda _: self.trigger_all(),
                    {
                        "description": "Take a picture with all the cameras, using the software trigger"
                    },
                ),
                "capture_video": (
                    None,
                    lambda _: self.capture_video(),
                    {"description": "Trigger a full video capture workflow. Take pictures, copy them from the cameras, and stitch them together into a video."}
                )
            },
        }
        self.param_tree = ParameterTree(tree)

    def get_data(self, path: str):
        """Get non-json data, such as images or other binary objects."""
        try:
            splitpath = path.split("/", 1)
            match splitpath[0]:
                case "image":
                    return self.get_image(int(splitpath[1])), "jpeg"
                case "video":
                    return self.get_video(), "video"
                case _:
                    raise XmasTimesliceError(f"Unknown Data Path: {path}")
        except Exception as err:
            # TODO: more explicit error handling
            raise XmasTimesliceError(err)

    def get_image(self, cam_num: int):
        """Return the image data from the camera."""
        try:
            data = self.cameras[cam_num].get_image()
            return data
        except CameraError as err:
            raise XmasTimesliceError(err)

    def get_video(self):
        """Return the video data from the server."""
        try:
            filename = path.join(self.image_dir, "output.mp4")
            logging.debug(f"Returning Video data from {filename}")
            with open(filename, "rb") as vid:
                data = vid.read()
            return data
        except OSError as err:
            raise XmasTimesliceError(err)

    def initialize(self, adapters):
        """Initialize the controller with access to other adapters.

        This method is called after all adapters have been loaded and allows
        the controller to establish inter-adapter communication if needed.

        :param adapters: Dictionary mapping adapter names to adapter instances.
        """
        self.adapters = adapters
        logging.debug(f"Adapters initialized: {list(adapters.keys())}")
        # Add to param tree if needed post-initialization

    def cleanup(self):
        """Clean up controller resources and state.

        This method should be implemented to properly clean up any resources,
        close connections, or perform other shutdown tasks when the controller
        is being stopped or destroyed.
        """
        logging.info("Cleaning up XmasTimesliceController")
        for camera in self.cameras:
            camera.cleanup()

    def get(self, path, with_metadata=False):
        """Get data from the controller at the specified path.

        :param path: The path string identifying the resource to retrieve.
        :param with_metadata: Whether to include metadata in the response.

        :return: The requested data, format depends on controller implementation.
        """
        try:
            return self.param_tree.get(path, with_metadata)
        except (ParameterTreeError, CameraError) as error:
            logging.error(error)
            raise XmasTimesliceError(error)

    def set(self, path, data):
        """Set data in the controller at the specified path.

        :param path: The path string identifying the resource to modify.
        :param data: The data to set at the specified path.
        """
        try:
            self.param_tree.set(path, data)
        except (ParameterTreeError, CameraError) as error:
            logging.error(error)
            raise XmasTimesliceError(error)

    def arm_all(self, arm: bool):
        """Arm or disarm all the connected cameras."""
        for cam in self.cameras:
            cam.arm(arm)

    def lock_all(self, lock: bool):
        """Lock or Unlock exposure on all connected cameras."""
        for cam in self.cameras:
            cam.lock_exposure(lock)

    def trigger_all(self):
        """Use the GPIO trigger to trigger all cameras to take a picture."""
        # for cam in self.cameras:
        #     cam.trigger()
        logging.info("Pulsing Trigger Pin")
        self.trigger_pin.off()
        self.trigger_pin.on()
        self.trigger_pin.off()
        logging.info(f"Starting Camera Monitoring for {len(self.cameras)} cameras")
        for cam in self.cameras:
            logging.info(f"Monitor Camera {cam.number}")
            # Start the capture callback on each camera, to monitor when its finished capturing an image
            cam.start_capture_callback()
        

    def capture_video(self):
        """Trigger a full timeslice video workflow.
        
        - Get all cameras to take a picture.
        - Copy the pictures from each camera.
        - stitch them together into a video.
        """
        self.state = "capturing"
        self.trigger_all()
        self.videoCaptureCallback.start()

    def downloadImagesCallback(self):
        """Download images from cameras, without blocking for the entire time."""
        for index, shot_id in enumerate(self.image_downloaded):
            if shot_id != self.cameras[index].shot_status.get("shot_id", 0):
                logging.info(f"Getting image from camera {index}")
                self.state_num = index
                try:
                    self.images[index] = self.cameras[index].get_image()
                    logging.info(f"Image downloaded from camera {index}")
                except CameraError:
                    self.download_error_number += 1
                    if self.download_error_number >= self.max_download_error:
                        logging.error(f"Cancelling Capture as camera {index} caused too many errors during image download.")
                        self.videoCaptureCallback.stop()
                        self.downloadCallback.stop()
                        self.state = "init"
                    return
                self.image_downloaded[index] = self.cameras[index].shot_status.get("shot_id")
                self.download_error_number = 0
                return
        logging.info("Download Appears Complete")
        self.downloadCallback.stop()



    def monitorVideoCaptureCallback(self):
        """Monitor the status of a video capture."""
        states = [cam.shot_status.get("state", "disconnected") for cam in self.cameras]

        if "capturing" in states:
            logging.info("Waiting for Capture to finish")
            self.state = "capturing"
        elif all([state == "armed" for state in states]) and self.state == "capturing":
            logging.info("All Cameras finished Capture. Move to copying data")
            self.state = "downloading"
            self.downloadCallback.start()
        elif self.state == "downloading" and not self.downloadCallback.is_running():
            # cam.get_image blocks, so to get here we've downloaded every image (i think)
            logging.info("Starting Video Compilation")
            self.state = "compiling"
            shape = (self.cameras[0].shot_status["width"], self.cameras[0].shot_status["height"])
            video_name = path.join(self.image_dir, "output.mp4")
            vid = cv2.VideoWriter(video_name, cv2.VideoWriter_fourcc(*'avc1'), self.FRAMERATE, shape)
            for i in range(2):
                # do it twice, to make the loop a little nicer
                for i, image in enumerate(self.images):
                    logging.info(f"Writing frame {i} to video")
                    decoded = cv2.imdecode(np.asarray(bytearray(image), dtype=np.uint8), cv2.IMREAD_COLOR)
                    vid.write(decoded)
            vid.release()
        elif self.state == "compiling":
            logging.info(f"Video finished compiling and is ready for viewing.")
            self.state = "ready"
            self.videoCaptureCallback.stop()

