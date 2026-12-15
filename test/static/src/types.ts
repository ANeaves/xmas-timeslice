export type CameraIndex = 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7;
export const cameras: readonly CameraIndex[] = [0, 1, 2, 3, 4, 5, 6, 7];
export type CameraState = "disarmed" | "armed" | "arming" | "capturing" | "powering_down" | "disconnected"
export type ControllerState = "idle" | "start" | "download" | "compile" | "complete" | "error"

type CameraTree = {
  status: {
    state: CameraState;
    ip: string;
    error: string;
    missed: number;
    shot_id: number;
    size: number;
    width: number;
    height: number;
    uptime_ms: number;
  }
  control: {
    arm: boolean;
    auto_disarm: number;
    exposure_lock: boolean;
    trigger: null;
  }
}

/**An Interface to define the shape of the Parameter Tree from the Odin Control Adapter.
* Define Parameter Names and Types here to allow your IDE to know what they are
* if and when accessing the data within your App
* */
export interface EndpointParams {
  /* Add any Parameters you'll be using to this interface, such as this example*/
  cams: Record<`camera_${CameraIndex}`, CameraTree>;
  control: {
    state: ControllerState;
    state_num: number;
    arm_all: boolean;
    lock_all: boolean;
    trigger_all: boolean;
    capture_video: null;
    latest_video: string;
  }
  data: {
    image: Record<`${CameraIndex}`, null>;
    video: null;
  }
}