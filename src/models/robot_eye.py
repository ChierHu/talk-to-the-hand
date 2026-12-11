"""robot-eye: a camera that shows what the robot makes of what its wrist camera sees. The CONTROL tab can stream it."""

import asyncio
import base64
from typing import ClassVar, Mapping, Optional, Sequence, Tuple

from typing_extensions import Self
from viam.components.camera import Camera
from viam.media.video import CameraMimeType, NamedImage
from viam.proto.app.robot import ComponentConfig
from viam.proto.common import ResourceName, ResponseMetadata
from viam.resource.base import ResourceBase
from viam.resource.easy_resource import EasyResource
from viam.resource.types import Model, ModelFamily
from viam.services.generic import Generic
from viam.utils import struct_to_dict

REST = 0.2  # seconds between pictures when nothing has changed


class RobotEye(Camera, EasyResource):
    MODEL: ClassVar[Model] = Model(ModelFamily("hackathons", "talk-to-the-hand"), "robot-eye")

    service: Generic
    shown: Optional[str] = None

    @classmethod
    def new(cls, config: ComponentConfig, dependencies: Mapping[ResourceName, ResourceBase]) -> Self:
        camera = super().new(config, dependencies)
        camera.service = dependencies[Generic.get_resource_name(cls.service_name(config))]
        return camera

    @classmethod
    def validate_config(cls, config: ComponentConfig) -> Tuple[Sequence[str], Sequence[str]]:
        return [str(Generic.get_resource_name(cls.service_name(config)))], []

    @staticmethod
    def service_name(config: ComponentConfig) -> str:
        return str(struct_to_dict(config.attributes).get("service", "simjam-test"))

    async def get_images(
        self, *, filter_source_names: Optional[Sequence[str]] = None, extra: Optional[dict] = None, timeout: Optional[float] = None, **kwargs,
    ) -> Tuple[Sequence[NamedImage], ResponseMetadata]:
        picture = (await self.service.do_command({"command": "eye"}))["picture"]
        if picture == self.shown:
            await asyncio.sleep(REST)
        self.shown = picture
        metadata = ResponseMetadata()
        metadata.captured_at.GetCurrentTime()
        return [NamedImage("robot-eye", base64.b64decode(picture), CameraMimeType.JPEG)], metadata

    async def get_properties(self, *, timeout: Optional[float] = None, **kwargs) -> Camera.Properties:
        return Camera.Properties(supports_pcd=False, mime_types=[CameraMimeType.JPEG])

    async def get_point_cloud(self, *, extra: Optional[dict] = None, timeout: Optional[float] = None, **kwargs) -> Tuple[bytes, str]:
        raise NotImplementedError("robot-eye only takes pictures; ask wrist-cam for depth")
