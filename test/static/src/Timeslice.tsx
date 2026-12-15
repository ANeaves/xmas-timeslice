import { EndpointButton, TitleCard, type AdapterEndpoint } from "@dssg/odin-react";
import { type ControllerState, type EndpointParams } from "./types";
import { Container, Row, Col, Modal, Alert, ProgressBar } from "react-bootstrap";
import { useEffect, useRef } from "react";
import style from "./style.module.css";

interface TimeslicePageProps {
  endpoint: AdapterEndpoint<EndpointParams>;
}

const TimeslicePage = ({ endpoint }: TimeslicePageProps) => {

  const videoRef = useRef<HTMLVideoElement>(null);

  const stateRef = useRef<ControllerState>("idle");

  useEffect(() => {
    console.log("State Update callback")
    const old_state = stateRef.current;
    stateRef.current = endpoint.data?.control.state ?? "error";
    if (["idle", "complete"].includes(stateRef.current)) {
      if (["start", "download", "compile", "complete"].includes(old_state) || endpoint.data?.control.latest_video != "") {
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

    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [endpoint.data?.control.state])


  const modalText = (state: ControllerState) => {
    switch (state) {
      case "start":
        return "Starting..."
      case "download":
        return "Downloading Images..."
      case "compile":
        return "Compiling Video..."
      case "error":
        return "Broken :("
      case "complete":
      case "idle":
        return "Finished!"
    }
  }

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
        <Row className="mt-2">
          <Col />
          <Col xs="auto">
            <video ref={videoRef} preload="auto" muted loop autoPlay poster="odin.png" width={1024} height={768} className={style.timesliceVideo} />
            <figcaption style={{ "justifySelf": "end" }}>{endpoint.data?.control.latest_video ?? "Unknown Video"}</figcaption>
          </Col>
          <Col />
        </Row>
      </TitleCard>
      <Modal show={!["idle", "complete"].includes(endpoint.data?.control.state ?? "idle")} >
        <Modal.Header>
          <Modal.Title>Capturing a Festive Timeslice...</Modal.Title>
        </Modal.Header>
        <Modal.Body>
          <Alert variant={endpoint.data?.control.state == "error" ? "danger" : "primary"}>
            {modalText(endpoint.data?.control.state ?? "error")}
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
