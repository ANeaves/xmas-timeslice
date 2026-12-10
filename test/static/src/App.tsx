import 'bootstrap/dist/css/bootstrap.min.css';

import { OdinApp, useAdapterEndpoint } from "@dssg/odin-react";
import Page from "./Page";
import type { EndpointParams } from './types';
import { CameraPage } from './Cameras';
import { TimeslicePage } from './Timeslice';

const App = () => {

  // Connect to the Odin Control Adapter you specified.
  // More endpoints for other adapters can be created.
  const endpoint = useAdapterEndpoint<EndpointParams>("xmas_timeslice", import.meta.env.VITE_ENDPOINT_URL, 2000);

  return (
    <OdinApp title="Pico Timeslice" navLinks={["Home", "Cameras"]}>
      <TimeslicePage endpoint={endpoint}/>
      <CameraPage endpoint={endpoint}/>
    </OdinApp>
  )
}

export default App
