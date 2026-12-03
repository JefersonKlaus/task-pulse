"""Inbound adapter of this Lambda: POST /forum/topics/{id}/close -> use case. `handle(event, deps)` is what the local
server and the tests call; `lambda_handler` is what AWS calls, plugged into DynamoDB."""
from pulse_core.adapters.api_gateway import endpoint
from pulse_core.adapters.aws import aws_dependencies

from .use_case import vote_close_topic

handle = endpoint(lambda deps, r: vote_close_topic(deps, r.owner, r.id, r.body))


def lambda_handler(event, context):
    return handle(event, aws_dependencies())
