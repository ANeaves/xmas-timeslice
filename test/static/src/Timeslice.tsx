import { EndpointButton, TitleCard, type AdapterEndpoint } from "@dssg/odin-react";
import type { EndpointParams } from "./types";
import { Container, Row, Col, Modal, Alert, ProgressBar } from "react-bootstrap";
import { useEffect, useRef } from "react";
import style from "./style.module.css";

interface TimeslicePageProps {
  endpoint: AdapterEndpoint<EndpointParams>;
}

const TimeslicePage = ({ endpoint }: TimeslicePageProps) => {

  const videoRef = useRef<HTMLVideoElement>(null);


  useEffect(() => {
    console.log("State Update callback")
    if (endpoint.data?.control.state == "complete") {
      console.log("State became Complete, we can load the video!");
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
  }, [endpoint.data?.control.state])


  return (
    <Container>
      <TitleCard title="Christmas Timeslice">
        <Row>
          <Col className="d-grid gap-2">
            <EndpointButton size="lg" endpoint={endpoint} fullpath={"control/capture_video"} value={true} disabled={!endpoint.data?.control.arm_all}>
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
      <Modal show={!["idle", "complete"].includes(endpoint.data?.control.state ?? "idle")} >
        <Modal.Header>
          <Modal.Title>Capturing a Festive Timeslice...</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <Alert variant={endpoint.data?.control.state == "error" ? "danger" : "primary"}>
            {endpoint.data?.control.state ?? "UNKNOWN"}
          </Alert>
          {endpoint.data?.control.state == "download" &&
            <ProgressBar now={((endpoint.data?.control.state_num ?? 0) / 7) * 100 || (1 / 7) * 100} label={endpoint.data?.control.state_num ?? 0} />
          }
        </Modal.Body>
      </Modal>
    </Container>
  )
}

export { TimeslicePage }
