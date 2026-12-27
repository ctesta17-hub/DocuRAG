import json
import logging
import azure.functions as func

app = func.FunctionApp()

@app.event_grid_trigger(arg_name="event")
@app.service_bus_queue_output(
    arg_name="msg", queue_name="ingestion-jobs", connection="SbConnection"
)
def on_blob_created(event: func.EventGridEvent, msg: func.Out[str]):
    data = event.get_json()
    job = {"blob_url": data.get("url"), "event_type": event.event_type}
    logging.info(f"Job accodato: {job}")
    msg.set(json.dumps(job))