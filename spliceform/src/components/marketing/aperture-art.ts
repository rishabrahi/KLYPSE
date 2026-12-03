import { CanvasTexture, SRGBColorSpace } from "three";

export const sourceFrame = { width: 5.76, height: 3.24, x: -0.54, y: 0.04 };
export const portraitFrame = { width: 1.53, height: 2.72 };
const subjectU = 0.775;
const subjectV = 0.45;

export const cropCenterX = sourceFrame.x + (subjectU - 0.5) * sourceFrame.width;
export const cropCenterY = sourceFrame.y + (subjectV - 0.5) * sourceFrame.height;

const cropWidth = portraitFrame.width / sourceFrame.width;
const cropHeight = portraitFrame.height / sourceFrame.height;

export const portraitUvs = new Float32Array([
  subjectU - cropWidth / 2, subjectV + cropHeight / 2,
  subjectU + cropWidth / 2, subjectV + cropHeight / 2,
  subjectU - cropWidth / 2, subjectV - cropHeight / 2,
  subjectU + cropWidth / 2, subjectV - cropHeight / 2,
]);

export function frameSegments(width: number, height: number, bracket = 0) {
  const x = width / 2;
  const y = height / 2;

  if (!bracket) {
    return new Float32Array([
      -x, -y, 0, x, -y, 0,
      x, -y, 0, x, y, 0,
      x, y, 0, -x, y, 0,
      -x, y, 0, -x, -y, 0,
    ]);
  }

  return new Float32Array([-1, 1].flatMap(sideX =>
    [-1, 1].flatMap(sideY => [
      sideX * (x - bracket), sideY * y, 0,
      sideX * x, sideY * y, 0,
      sideX * x, sideY * y, 0,
      sideX * x, sideY * (y - bracket), 0,
    ]),
  ));
}

export function makePortraitType() {
  const image = document.createElement("canvas");
  image.width = 400;
  image.height = Math.floor(image.width * 16 / 9);
  const context = image.getContext("2d");
  if (!context) return null;

  const { width, height } = image;
  const shade = context.createLinearGradient(0, height * 0.31, 0, height);
  shade.addColorStop(0, "rgba(14, 15, 10, 0)");
  shade.addColorStop(1, "rgba(14, 15, 10, .78)");
  context.fillStyle = shade;
  context.fillRect(0, 0, width, height);

  const style = getComputedStyle(document.documentElement);
  const serif = style.getPropertyValue("--font-editorial").trim() || "Georgia";
  const mono = style.getPropertyValue("--font-mono").trim() || "monospace";
  context.strokeStyle = "rgba(250, 245, 224, .58)";
  context.lineWidth = 1.3;
  context.setLineDash([5, 6]);
  context.strokeRect(27, 74, width - 54, height - 148);
  context.setLineDash([]);

  context.fillStyle = "rgba(20, 23, 14, .78)";
  context.beginPath();
  context.roundRect(18, 18, 152, 33, 3);
  context.fill();
  context.fillStyle = "#dcef89";
  context.beginPath();
  context.arc(31, 34, 3.5, 0, 2 * Math.PI);
  context.fill();
  context.fillStyle = "#f3ecda";
  context.font = `13px ${mono}`;
  context.fillText("SHORT · 9:16", 43, 39);

  context.fillStyle = "#fcf3dc";
  context.font = `67px ${serif}, Georgia, serif`;
  context.fillText("The quiet", 40, height - 184);
  context.fillStyle = "#dcef89";
  context.font = `italic 82px ${serif}, Georgia, serif`;
  context.fillText("miles.", 40, height - 107);

  context.fillStyle = "#f3ecda";
  context.font = `13px ${mono}`;
  context.textAlign = "right";
  context.fillText("00:08 / EXCERPT", width - 21, height - 24);

  const texture = new CanvasTexture(image);
  texture.colorSpace = SRGBColorSpace;
  return texture;
}
