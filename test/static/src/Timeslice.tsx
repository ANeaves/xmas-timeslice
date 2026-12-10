import { EndpointButton, TitleCard, type AdapterEndpoint } from "@dssg/odin-react";
import type { EndpointParams } from "./types";
import { Container, Row, Col, Modal, Alert, Button, ProgressBar } from "react-bootstrap";
import { useRef, useState } from "react";
import style from "./style.module.css";

interface TimeslicePageProps {
  endpoint: AdapterEndpoint<EndpointParams>;
}

const TimeslicePage = ({ endpoint }: TimeslicePageProps) => {

  const videoRef = useRef<HTMLVideoElement>(null);

  const [show, setShow] = useState(false);

  const updateVideo = () => {
    endpoint.get<Blob>("data/video", { responseType: "blob" })
      .then(result => {
        const video = videoRef.current;
        if (video) {
          console.log("Loading video...");
          URL.revokeObjectURL(video.src);
          video.src = URL.createObjectURL(result);
          video.play();
        }
      }).catch(error => {
        console.error("Video Loading Failed: ", error);
      })
  }

  return (
    <Container>
      <TitleCard title="Christmas Timeslice">
        <Row>
          <Col className="d-grid gap-2">
            <EndpointButton size="lg" endpoint={endpoint} fullpath={"control/capture_video"} value={true} disabled={!endpoint.data?.control.arm_all} post_method={() => setShow(true)}>
              Take Timeslice
            </EndpointButton>
          </Col>
        </Row>
      </TitleCard>
      <TitleCard>
        <Row>
          <Col>
            <video ref={videoRef} preload="auto" muted loop autoPlay poster="odin.png" width={800} height={600} className={style.timesliceVideo} />
          </Col>
        </Row>
      </TitleCard>
      <Modal show={show || !["init", "ready"].includes(endpoint.data?.control.state ?? "init")} onHide={() => setShow(false)}>
        <Modal.Header closeButton>
          <Modal.Title>Capturing a Christmas Timeslice...</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <Alert>{endpoint.data?.control.state ?? "UNKNOWN"}</Alert>
          <ProgressBar now={((endpoint.data?.control.state_num ?? 0) / 7) * 100 || (1 / 7) * 100} label={endpoint.data?.control.state_num ?? 0}/>
        </Modal.Body>
        <Modal.Footer>
          <Button onClick={() => { updateVideo(); setShow(false) }}>View Video</Button>
        </Modal.Footer>
      </Modal>
    </Container>
  )
}

export { TimeslicePage }
