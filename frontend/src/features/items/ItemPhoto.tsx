/**
 * Item photo thumbnail (post-v1). The access token lives in memory, so a
 * plain <img src> cannot authenticate — the image is pulled through the
 * API client and shown via a data: URL (see photoUtils.ts).
 */
import { Avatar } from "antd";
import { PictureOutlined } from "@ant-design/icons";
import { useItemPhotoUrl } from "./photoUtils";

export function ItemPhotoThumb({
  itemId,
  hasPhoto,
  size = 36,
}: {
  itemId: number;
  hasPhoto: boolean;
  size?: number;
}) {
  const url = useItemPhotoUrl(itemId, hasPhoto);
  if (!url) {
    return (
      <Avatar
        shape="square"
        size={size}
        icon={<PictureOutlined />}
        style={{ flexShrink: 0 }}
      />
    );
  }
  return (
    <img
      src={url}
      alt=""
      width={size}
      height={size}
      style={{ objectFit: "cover", borderRadius: 4, flexShrink: 0 }}
    />
  );
}
