import csv
import re
from datetime import datetime
from typing import Optional
from urllib.parse import urlparse

import requests

from oth.config import get_config
from oth.output_hub import oh

from .schema import (
    Completion,
    DatabaseBackend,
    DatabaseWriteRejectedError,
    Event,
    Metrics,
    Run,
)


class InfluxDBDatabase(DatabaseBackend):
    """A backend that writes records to InfluxDB.

    It will be configured by the ``influxdb_*`` settings
    of the config (``OTHCTL_INFLUXDB_*``), write runs,
    events and metrics as points, and cannot be read back,
    so ``IS_READABLE`` stays False.
    """

    IS_READABLE: bool = False

    def __init__(self, uri: str, token: str):
        """This class must be initialized for one URI and one token.
        It is optional for that URI to URL-encode additional fields
        such as bucket, org, and precision.
        """

        config = get_config()
        self.uri = uri
        self.token = token

        # URL must be set from URI, all other variables have defaults
        self.url = None
        self.bucket = None
        self.org = None
        # Default precision, will be overridden if URI provides one
        self.precision = "us"
        self.dryrun = config.influxdb_dry_run
        self.disable = config.influxdb_disable

        self._validate()

    def log_run(self, run: Run) -> None:
        """Posts an Run to InfluxDB."""
        oh.log_debug(f"Logging Run for test id: {run.run_id} to InfluxDB.")
        config = get_config()

        payload = "runs"
        payload += f",machine={config.machine_name}"
        payload += f",runtag={run.run_tag}"
        payload += f",application={run.application}"
        payload += f",test={run.test}"
        payload += " "
        payload += f'run_id="{run.run_id}"'
        payload += f',path_to_test="{run.path_to_test}"'
        payload += f',path_to_run="{run.path_to_run}"'
        payload += f',path_to_build="{run.path_to_build}"'
        payload += f',launch_user="{run.launch_user}"'
        payload += f',launch_host="{run.launch_host}"'
        payload += f',scheduler="{run.scheduler}"'
        payload += f',scheduler_account="{run.scheduler_account}"'

        if isinstance(run.time_utc, str):
            payload += f" {self._event_time_to_timestamp(run.time_utc)!s}"
        elif isinstance(run.time_utc, datetime):
            payload += f" {self._datetime_to_timestamp(run.time_utc)!s}"
        else:
            raise ValueError("Run time_utc is not a recognized data type.")

        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }

        self._send_message(self._get_write_url(), payload, headers)

    def log_event(
        self,
        event: Event,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        """Posts an event to InfluxDB."""
        oh.log_debug(
            f"Logging event {event.name} for test id: {event.run_id} to InfluxDB."
        )
        config = get_config()

        # Initialize the tags for InfluxDB record
        payload = "events"
        payload += f",machine={config.machine_name}"
        payload += f",runtag={config.system_log_tag}"
        payload += f",application={application}"
        payload += f",test={test}"
        payload += " "
        payload += f'run_id="{event.run_id}"'
        payload += f',name="{event.name}"'
        payload += f',state="{event.state}"'
        payload += f',details="{event.details!s}"'

        if isinstance(event.time_utc, str):
            payload += f" {self._event_time_to_timestamp(event.time_utc)!s}"
        elif isinstance(event.time_utc, datetime):
            payload += f" {self._datetime_to_timestamp(event.time_utc)!s}"
        else:
            raise ValueError("Event time_utc is not a recognized data type.")

        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }

        self._send_message(self._get_write_url(), payload, headers)

    def log_metrics(
        self,
        metrics: Metrics,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        """Posts metrics to InfluxDB."""
        oh.log_debug(f"Posting metrics from test id: {metrics.run_id} to InfluxDB")
        config = get_config()

        # Initialize the tags for record string
        payload = "metrics"
        payload += f",machine={config.machine_name}"
        payload += f",runtag={config.system_log_tag}"
        payload += f",application={application}"
        payload += f",test={test}"
        payload += " "
        payload += f'run_id="{metrics.run_id}",'

        metrics_entries = []
        for k, v in metrics.metrics.items():
            if self._is_numeric(str(v)):
                metrics_entries.append(f"{k}={v}")
            else:
                metrics_entries.append(f'{k}="{v.replace(" ", "_")}"')
        payload += ",".join(metrics_entries)

        if isinstance(metrics.time_utc, str):
            payload += f" {self._event_time_to_timestamp(metrics.time_utc)!s}"
        elif isinstance(metrics.time_utc, datetime):
            payload += f" {self._datetime_to_timestamp(metrics.time_utc)!s}"
        else:
            raise ValueError("Metric time_utc is not a recognized data type.")

        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }

        self._send_message(self._get_write_url(), payload, headers)

    def log_completion(
        self,
        completion: Completion,
        application: Optional[str] = None,
        test: Optional[str] = None,
    ) -> None:
        """Posts Completion record to InfluxDB."""
        oh.log_debug(f"Posting completion for test id: {completion.run_id} to InfluxDB")
        config = get_config()

        # Initialize the tags for record string
        payload = "completions"
        payload += f",machine={config.machine_name}"
        payload += f",runtag={config.system_log_tag}"
        payload += f",application={application}"
        payload += f",test={test}"
        payload += " "
        payload += f'run_id="{completion.run_id}"'
        payload += f',final_state="{completion.final_state}"'
        payload += f',job_id="{completion.job_id!s}"'
        payload += f',exit_code="{completion.exit_code!s}"'

        if isinstance(completion.time_utc, str):
            payload += f" {self._event_time_to_timestamp(completion.time_utc)!s}"
        elif isinstance(completion.time_utc, datetime):
            payload += f" {self._datetime_to_timestamp(completion.time_utc)!s}"
        else:
            raise ValueError("Completion time_utc is not a recognized data type.")

        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }

        self._send_message(self._get_write_url(), payload, headers)

    def log_external_metrics(self, table: str, tags: dict, values: dict, log_time: str):
        """Posts external metrics to InfluxDB."""
        oh.log_debug("Posting external metrics to InfluxDB")

        # Initialize the tags for record string
        payload = table

        for tag_name in tags:
            payload += f",{tag_name}={tags[tag_name]}"

        payload += " "
        payload += ",".join([f"{k}={v}" for k, v in values.items()])
        payload += f" {self._event_time_to_timestamp(log_time)!s}"
        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "application/json",
        }

        self._send_message(self._get_write_url(), payload, headers)

    def query(self, query):
        """Send a Flux query to InfluxDB, return the results

        Parameters:
            query: a Flux-formatted query string

        Returns:
            a list of dictionary objects
        """
        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/vnd.flux",
            "Accept": "application/json",
        }

        oh.log_debug(f"Sending query: {query} to: {self.url}/api/v2/query")
        r = requests.post(
            f"{self.url}/api/v2/query?org={self.org}", data=query, headers=headers
        )
        r.raise_for_status()
        rdc = r.content.decode("utf-8")
        resp = list(csv.reader(rdc.splitlines(), delimiter=","))
        # each entry in series is a record
        col_names = resp[0]
        # Transforming into list of dictionaries
        ret_data = []
        for entry_index in range(1, len(resp)):
            data_tmp = {}
            if len(resp[entry_index]) == 0:
                # Empty row, usually just a spacing formality
                continue
            if len(resp[entry_index]) < len(col_names):
                oh.log_error(
                    f"Not enough columns in row. Skipping row: {resp[entry_index]}."
                )
                continue
            # First column is useless
            for c_index in range(1, len(col_names)):
                # Ignore result, table & _time
                if col_names[c_index] not in ["result", "table", "_time"]:
                    data_tmp[col_names[c_index]] = resp[entry_index][c_index]
            ret_data.append(data_tmp)
        return ret_data

    def _get_write_url(self):
        """Construct the URL for the Write API endpoint"""
        return f"{self.url}/api/v2/write?org={self.org}&bucket={self.bucket}&precision={self.precision}"

    def _validate(self):
        """Parses the provided URI, looking for bucket, org,
        and precision.
        Strips the URI down to just the protocol & hostname.
        """

        parsed = urlparse(self.uri)
        # Check for a specified protocol (http, https)
        if len(parsed.scheme) == 0:
            raise ValueError(
                "The InfluxDB URI must specify protocol (http, https, etc)."
            )

        # Get the raw URL for the InfluxDB server
        self.url = f"{parsed.scheme}://{parsed.netloc}"

        # URL-encoded args override global defaults
        for arg in parsed.query.split("&"):
            arg_split = arg.split("=")
            if arg_split[0] == "bucket":
                self.bucket = arg_split[1]
            elif arg_split[0] == "org":
                self.org = arg_split[1]
            elif arg_split[0] == "precision":
                self.precision = arg_split[1]
            else:
                raise ValueError(f"Unrecognized URL-encoded keyword: {arg_split[0]}")

        if (not self.bucket) or (not self.org):
            message = (
                f"The bucket and org for InfluxDB server at {self.url} were not set."
            )
            message += f" The InfluxDB URI was {self.uri}."
            raise ValueError(message)

        # Finally, call is_alive to see if the DB is responding
        self._is_alive()

    def _is_alive(self):
        """
        Query the /api/v2/buckets endpoint of the InfluxDB server to check for the specified bucket.
        """
        if self.dryrun:
            oh.log_error("InfluxDB dry-run set, skipping endpoint verification.")
            return

        headers = {
            "Authorization": f"Token {self.token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

        oh.log_debug(
            f"Using the following endpoint for InfluxDB health check and bucket verification: {self.url}/api/v2/buckets"
        )
        r = requests.get(f"{self.url}/api/v2/buckets", headers=headers)
        r.raise_for_status()
        resp = r.json()

        if "buckets" not in resp:
            raise ValueError("no buckets found in the InfluxDB instance")

        if not any(self.bucket == r["name"] for r in resp["buckets"]):
            raise ValueError(f"Could not find bucket {self.bucket}.")

    def _send_message(self, full_url: str, message: str, headers: dict):
        """
        Sends the message to InfluxDB with the associated headers
        """

        if self.dryrun:
            oh.log_error(f"InfluxDB dry-run is set. Message: {message}")
            return

        oh.log_debug(f"Sending message to InfluxDB: {message}")
        r = requests.post(full_url, data=message.encode("utf-8"), headers=headers)

        if r.status_code == 200 or r.status_code == 204:
            oh.log_debug(
                f"Logged to InfluxDB successfully ({r.status_code}, {r.reason}): {message}"
            )
        else:
            raise DatabaseWriteRejectedError(
                f"Failed to post to InfluxDB. Message: {message}, Response: {r.status_code} - {r.reason}"
            )

    def _datetime_to_timestamp(self, event_time: datetime):
        return self._event_time_to_timestamp(
            event_time.strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        )

    def _event_time_to_timestamp(self, event_time: str):
        """Converts a time string to Unix timestamp in UTC"""

        # Check for different time formats
        if re.search(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z$",
            event_time,
        ):
            # YYYY-MM-DDTHH:MM:SS.UUUUUUZ
            log_time = datetime.strptime(event_time, "%Y-%m-%dT%H:%M:%S.%fZ")  # noqa: DTZ007
        elif re.search(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}$",
            event_time,
        ):
            # YYYY-MM-DDTHH:MM:SS.UUUUUU -- this is the default harness output
            log_time = datetime.strptime(event_time, "%Y-%m-%dT%H:%M:%S.%f")  # noqa: DTZ007
        elif re.search(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$", event_time
        ):
            # YYYY-MM-DDTHH:MM:SSZ
            log_time = datetime.strptime(event_time, "%Y-%m-%dT%H:%M:%SZ")  # noqa: DTZ007
        elif re.search(
            r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$", event_time
        ):
            # YYYY-MM-DDTHH:MM:SS
            log_time = datetime.strptime(event_time, "%Y-%m-%dT%H:%M:%S")  # noqa: DTZ007
        else:
            raise ValueError(f"Unrecognized time format in string {event_time}.")

        if self.precision == "ms":
            return round(datetime.timestamp(log_time) * 1000)
        elif self.precision == "us":
            return round(datetime.timestamp(log_time) * 1000 * 1000)
        elif self.precision == "ns":
            return round(datetime.timestamp(log_time) * 1000 * 1000) * 1000
        else:
            raise ValueError(f"Unknown InfluxDB precision: {self.precision}")

    def _is_numeric(self, s: str):
        """Checks if a string is a recognized numeric format"""
        number_regex = re.compile(r"^[-]?([0-9]*\.)?[0-9]+([eE]{1}[+-]?[0-9]+)?$")
        return bool(number_regex.match(s))
