"""Controller Module for Xmas Timeslice."""

import logging
from typing import Literal
import cv2
import numpy as np
from os import path, listdir
from odin_control.adapters.parameter_tree import ParameterTree, ParameterTreeError
from odin_control.adapters.base_controller import BaseController, BaseError
from tornado.ioloop import PeriodicCallback, IOLoop
import gpiozero

from xmas_timeslice.camera import Camera, CameraError
from xmas_timeslice.StateMachine import StateMachine, State

controller_state = Literal["idle", "start", "download", "compile", "complete", "error"]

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

        self.monitorStateMachine = CameraMonitorMachine(self)
        self.monitorStateMachine.go_to_state("idle")

        self.stateCallback = PeriodicCallback(self.monitorVideoCaptureCallback, 500)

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
                    lambda: self.monitorStateMachine.get_state_name(),
                    None,
                    {"description": "Current state of the Adapter"}
                ),
                "state_num": (
                    lambda: self.monitorStateMachine.camera_num,
                    None,
                    {"description": "Which camera are we currently looking at."}
                ),
                "latest_video": (
                    self.get_video_name,
                    None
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
            filename = self.monitorStateMachine.last_video
            if filename:
                logging.debug(f"Returning Video data from {filename}")
                with open(filename, "rb") as vid:
                    data = vid.read()
                return data
        except OSError as err:
            raise XmasTimesliceError(err)

    def get_video_name(self):
        """Return the name of the latest video."""
        return path.basename(self.monitorStateMachine.last_video)

    def initialize(self, adapters):
        """Initialize the controller with access to other adapters.

        This method is called after all adapters have been loaded and allows
        the controller to establish inter-adapter communication if needed.

        :param adapters: Dictionary mapping adapter names to adapter instances.
        """
        self.adapters = adapters
        logging.debug(f"Adapters initialized: {list(adapters.keys())}")
        self.stateCallback.start()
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
        logging.info("Triggering Cameras via GPIO")
        self.trigger_pin.off()
        self.trigger_pin.on()
        self.trigger_pin.off()
        for cam in self.cameras:
            cam.is_capturing = True

    def capture_video(self):
        """Trigger a full timeslice video workflow.
        
        - Get all cameras to take a picture.
        - Copy the pictures from each camera.
        - stitch them together into a video.
        """
        logging.info("Button Pressed, beginning Time Slice...")
        self.monitorStateMachine.go_to_state("start")

    def monitorVideoCaptureCallback(self):
        """Monitor the status of a video capture."""
        self.monitorStateMachine.update()


class CameraMonitorMachine(StateMachine):

    def __init__(self, controller: XmasTimesliceController):
        super().__init__()
        self.controller = controller
        self.camera_num = 0
        self.images: list[bytes] = [None] * controller.NUM_CAMERAS
        self.image_downloaded = [0] * controller.NUM_CAMERAS

        self.last_video = ""

        self.add_state(IdleState())
        self.add_state(StartState())
        self.add_state(DownloadingState())
        self.add_state(CompileState())
        self.add_state(CompleteState())
        self.add_state(ErrorState())


    def go_to_state(self, state_name: controller_state):
        return super().go_to_state(state_name)

    def get_state_name(self) -> controller_state:
        return self.state.name


class IdleState(State):

    @property
    def name(self):
        return "idle"

    def update(self, machine: CameraMonitorMachine):
        if machine.controller.button.is_held:
            logging.info("Snowglobe Detected, beginning Time Slice...")
            machine.go_to_state("start")



class StartState(State):


    def __init__(self):
        super().__init__()
        self.cam_shot_ids = [0] * 8

    @property
    def name(self):
        return "start"

    def enter(self, machine: CameraMonitorMachine):
        super().enter(machine)
        self.cam_shot_ids = [int(cam.shot_status.get("shot_id", 0)) for cam in machine.controller.cameras]
        machine.controller.trigger_all()
        return self

    def update(self, machine: CameraMonitorMachine):
        for index, cam in enumerate(machine.controller.cameras):
            if cam.is_capturing:
                cam.get_shot_status()
                if cam.shot_status.get("shot_id", 0) > self.cam_shot_ids[index] and cam.shot_status.get("state", "capturing") not in ["disconnected", "capturing"]:
                    logging.debug(f"Camera {index} capture complete")
                    cam.is_capturing = False
                return

        if not any([cam.is_capturing for cam in machine.controller.cameras]):
            machine.go_to_state("download")
        else:
            logging.debug(f"Awaiting {sum([cam.is_capturing for cam in machine.controller.cameras])} cameras to finish imaging.")


class DownloadingState(State):

    def __init__(self):
        self.download_error = 0
        self.max_error = 5

    @property
    def name(self):
        return "download"

    def enter(self, machine: CameraMonitorMachine):
        super().enter(machine)
        machine.camera_num = 0
        machine.images = [None] * machine.controller.NUM_CAMERAS
        self.download_error = self.max_error
        return self

    def update(self, machine: CameraMonitorMachine):

        for index, image in enumerate(machine.images):
            if image == None:
                logging.info(f"Downloading Image from Camera {index}")
                try:
                    machine.images[index] = machine.controller.cameras[index].get_image()
                    logging.info(f"Image {index} successfully downloaded")
                    self.download_error = self.max_error
                    machine.camera_num = index
                except CameraError:
                    self.download_error -= 1
                    if not self.download_error:
                        logging.error(f"Cancelling download, camera {index} reached max error limit {self.max_error}")
                        machine.go_to_state("error")
                return
                
        machine.go_to_state("compile")

    def exit(self, machine):
        logging.info("All Images Downloaded")


class CompileState(State):

    @property
    def name(self):
        return "compile"

    def enter(self, machine):
        super().enter(machine)
        file_num = 0
        self.filepath = path.join(machine.controller.image_dir, f"snowglobe_timeslice_{file_num}.mp4")
        while path.isfile(self.filepath):
            file_num += 1
            self.filepath = path.join(machine.controller.image_dir, f"snowglobe_timeslice_{file_num}.mp4")
        return self

    def update(self, machine: CameraMonitorMachine):
        shape = (machine.controller.cameras[0].shot_status.get("width", 1024), machine.controller.cameras[0].shot_status.get("height", 764))
        
        vid = cv2.VideoWriter(self.filepath, cv2.VideoWriter_fourcc(*'avc1'), machine.controller.FRAMERATE, shape)
        for _ in range(2):
            # do it twice for a smoother loop
            for i, image in enumerate(machine.images):
                logging.debug(f"Writing frame {i} to video")
                decoded = cv2.imdecode(np.asarray(bytearray(image), dtype=np.uint8), cv2.IMREAD_COLOR)
                vid.write(decoded)
        vid.release()
        machine.go_to_state("complete")

    def exit(self, machine: CameraMonitorMachine):
        machine.last_video = self.filepath


class CompleteState(State):

    @property
    def name(self):
        return "complete"

    def update(self, machine: CameraMonitorMachine):
        if not machine.controller.button.value:
            machine.go_to_state("idle")


class ErrorState(State):

    @property
    def name(self):
        return "error"







