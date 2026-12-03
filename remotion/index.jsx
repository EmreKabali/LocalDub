import React, {useMemo} from "react";
import {AbsoluteFill, Composition, OffthreadVideo, registerRoot, useCurrentFrame, useVideoConfig} from "remotion";
import {captionPages} from "./captions.mjs";

function SubtitledVideo({source, sentences}) {
  const frame = useCurrentFrame();
  const {fps, width, height, durationInFrames} = useVideoConfig();
  const fontSize = Math.max(12, Math.round(Math.min(width * 0.045, height * 0.055)));
  const pages = useMemo(() => {
    const context = document.createElement("canvas").getContext("2d");
    context.font = `600 ${fontSize}px Arial`;
    return captionPages(sentences, durationInFrames / fps, width * 0.8,
      text => context.measureText(text).width);
  }, [sentences, durationInFrames, fps, width, fontSize]);
  const page = pages.find(row => frame / fps >= row.start && frame / fps < row.end);
  return <AbsoluteFill style={{backgroundColor: "black"}}>
    <OffthreadVideo src={source} muted style={{width: "100%", height: "100%", objectFit: "contain"}} />
    {page && <AbsoluteFill style={{
      justifyContent: "flex-end", alignItems: "center", paddingBottom: height * 0.06,
      fontFamily: "Arial, sans-serif", fontSize, fontWeight: 600, lineHeight: 1.3,
      color: "white", textAlign: "center",
    }}>
      <div style={{
        maxWidth: "88%", padding: `${fontSize * 0.25}px ${fontSize * 0.5}px`,
        borderRadius: fontSize * 0.15, backgroundColor: "rgba(0,0,0,0.82)",
        overflowWrap: "anywhere", textShadow: "0 1px 3px black",
      }}>
        {page.lines.map((line, index) => <div key={index}>{line}</div>)}
      </div>
    </AbsoluteFill>}
  </AbsoluteFill>;
}

registerRoot(() => <Composition
  id="SubtitledVideo" component={SubtitledVideo}
  width={1920} height={1080} fps={30} durationInFrames={30}
  defaultProps={{source: "", sentences: []}}
  calculateMetadata={({props}) => ({
    width: props.width, height: props.height, fps: props.fps,
    durationInFrames: Math.ceil(props.duration * props.fps),
  })}
/>);
