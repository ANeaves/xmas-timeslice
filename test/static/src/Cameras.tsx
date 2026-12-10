import { EndpointButton, TitleCard, type AdapterEndpoint } from "@dssg/odin-react";

import { Row, Col, Container, Card, Alert, Badge, ButtonGroup, OverlayTrigger, Tooltip, Button, Image, ButtonToolbar } from "react-bootstrap";
import { Lock, Unlock, CameraVideo, CameraVideoOff } from "react-bootstrap-icons";
import { cameras, type CameraIndex, type CameraState, type EndpointParams } from "./types";
import { useRef, useState } from "react";


interface CameraPageProps {
  endpoint: AdapterEndpoint<EndpointParams>;
}

interface ImageProps {
  endpoint: AdapterEndpoint<EndpointParams>;
  num: CameraIndex;
}

const CameraPage = ({ endpoint }: CameraPageProps) => {

  return (
    <Container>
      <Row>
        <Col>
          <TitleCard title="Camera Controls">
            <Row xs={4}>
              {cameras.map(camera_num => (
                <Col className="mt-2">
                  <Camera
                    num={camera_num}
                    endpoint={endpoint}
                  />
                </Col>
              ))}
            </Row>
            <Row className="mt-2">
              <Col>
                <ButtonGroup className="me-2">
                  <OverlayTrigger overlay={<Tooltip>Arm All Cameras</Tooltip>}>
                    <EndpointButton endpoint={endpoint} fullpath={"control/arm_all"} value={true} variant="success" disabled={endpoint.data?.control.arm_all}>
                      <CameraVideo />
                    </EndpointButton>
                  </OverlayTrigger>
                  <OverlayTrigger overlay={<Tooltip>Disarm All Cameras</Tooltip>}>
                    <EndpointButton endpoint={endpoint} fullpath={"control/arm_all"} value={false} variant="danger" disabled={!endpoint.data?.control.arm_all}>
                      <CameraVideoOff />
                    </EndpointButton>
                  </OverlayTrigger>
                </ButtonGroup>
                <ButtonGroup className="me-2">
                  <OverlayTrigger overlay={<Tooltip>Lock all Camera exposure Settings</Tooltip>}>
                    <EndpointButton endpoint={endpoint} fullpath={"control/lock_all"} value={true} variant="success" disabled={endpoint.data?.control.lock_all || !endpoint.data?.control.arm_all}>
                      <Lock />
                    </EndpointButton>
                  </OverlayTrigger>
                  <OverlayTrigger overlay={<Tooltip>Unlock all Camera exposure settings</Tooltip>}>
                    <EndpointButton endpoint={endpoint} fullpath={"control/lock_all"} value={false} variant="warning" disabled={!endpoint.data?.control.lock_all || !endpoint.data?.control.arm_all}>
                      <Unlock />
                    </EndpointButton>
                  </OverlayTrigger>
                </ButtonGroup>
                <ButtonGroup>
                <EndpointButton size="lg" endpoint={endpoint} fullpath={"control/trigger_all"} value={true} disabled={!endpoint.data?.control.arm_all}>
                  Capture Image
                </EndpointButton>
                <EndpointButton size="lg" endpoint={endpoint} fullpath={"control/capture_video"} value={true} disabled={!endpoint.data?.control.arm_all}>
                  Take Timeslice
                </EndpointButton>
                </ButtonGroup>
              </Col>
            </Row>
          </TitleCard>
        </Col>
      </Row>
      <Row>
        <Col>
          <TitleCard title="Images">
            <Row xs={4}>
              {cameras.map(camera_num => (
                <Col className="mt-2">
                  <ImageDisplay endpoint={endpoint} num={camera_num} />
                </Col>
              ))}
            </Row>
          </TitleCard>
        </Col>
      </Row>
      <Row>
        <Col>
          <TitleCard title="Video">
            <Video endpoint={endpoint} />
          </TitleCard>
        </Col>
      </Row>
    </Container>
  )
}

const Camera = ({ endpoint, num }: ImageProps) => {

  const isConnected = (endpoint.data?.cams[`camera_${num}`].status.state ?? "disconnected") != "disconnected";
  const isArmed = endpoint.data?.cams[`camera_${num}`].control.arm ?? false;
  const isLocked = endpoint.data?.cams[`camera_${num}`].control.exposure_lock ?? false;

  return (
    <Card>
      <Card.Body>
        <Card.Title>{`Camera ${num}`}</Card.Title>
        <Card.Subtitle>
          <Row>
            <Col>
          <Badge bg={isConnected ? "success" : "danger"}>{endpoint.data?.cams[`camera_${num}`].status.state ?? "disconnected"}</Badge>
          </Col>
          <Col>
          <Badge>Shot Count: {endpoint.data?.cams[`camera_${num}`].status.shot_id}</Badge>
          </Col>
          </Row>
        </Card.Subtitle>
        <ButtonToolbar className="mt-2">
          <ButtonGroup size="sm" className="me-2">
            <OverlayTrigger overlay={<Tooltip>{isArmed ? "Disarm Camera" : "Arm Camera"} </Tooltip>}>
              <EndpointButton endpoint={endpoint} fullpath={`cams/camera_${num}/control/arm`} disabled={!isConnected}
                value={!isArmed} variant={isArmed ? "success" : "outline-danger"}>
                {endpoint.data?.cams[`camera_${num}`].control.arm ? <CameraVideo /> : <CameraVideoOff />}
              </EndpointButton>
            </OverlayTrigger>
            <OverlayTrigger overlay={<Tooltip>{isLocked ? "Unlock Exposure Settings" : "Lock Exposure Settings"} </Tooltip>}>
              <EndpointButton endpoint={endpoint} fullpath={`cams/camera_${num}/control/exposure_lock`} disabled={!isConnected || !isArmed}
                value={!isLocked} variant={isLocked ? "success" : "outline-warning"}>
                {endpoint.data?.cams[`camera_${num}`].control.exposure_lock ? <Lock /> : <Unlock />}
              </EndpointButton>
            </OverlayTrigger>
          </ButtonGroup>
          <EndpointButton size="sm" endpoint={endpoint} fullpath={`cams/camera_${num}/control/trigger`} disabled={!isConnected || !isArmed}>
            Take Photo
          </EndpointButton>
        </ButtonToolbar>
      </Card.Body>
    </Card>
  )
}

const ImageDisplay = ({ endpoint, num }: ImageProps) => {
  const [imgUrl, setImgUrl] = useState<string>("");

  const getImage = () => {
    endpoint.get<Blob>(`data/image/${num}`, { responseType: "blob" })
      .then(result => {
        URL.revokeObjectURL(imgUrl);
        const img_url = URL.createObjectURL(result);
        setImgUrl(img_url);
      }).catch(error => {
        console.error("Image Get Failed: ", error);
      })
  }

  return (
    <Image fluid src={imgUrl} alt={`Cam ${num} Image`} onClick={() => getImage()} />
  )
}


const Video = ({ endpoint }: Omit<ImageProps, "num">) => {
  const [vidUrl, setVidUrl] = useState<string>(null);
  const videoRef = useRef<HTMLVideoElement>(null);

  const getVideo = () => {
    endpoint.get<Blob>("data/video", { responseType: "blob" })
      .then(result => {
        console.log(result.type);
        URL.revokeObjectURL(vidUrl);
        const vid_url = URL.createObjectURL(result);
        setVidUrl(vid_url);
        const video = videoRef.current;
        if (video) {
          console.log("Loading Video");
          video.src = vid_url;
          video.play();

        }

      }).catch(error => {
        console.error("Video Get Failed: ", error);
      })
  }

  return (
    <video preload="auto" ref={videoRef} controls onClick={() => getVideo()} width={400} height={300} crossOrigin="anonymous" muted loop autoPlay>
      {/* <source src={`${import.meta.env.VITE_ENDPOINT_URL}/xmas_timeslice/data/video`} type="video/mp4"/> */}
    </video>
  )
}

export { CameraPage };