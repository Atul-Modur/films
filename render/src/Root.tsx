import React from 'react';
import {Composition} from 'remotion';
import {Explainer, ExplainerProps, CoverStill} from './Explainer';

const defaults: ExplainerProps = {fps: 30, totalFrames: 90, audio: null, scenes: [], captions: [], music: null};

export const Root: React.FC = () => (
  <>
  <Composition
    id="Explainer"
    component={Explainer as any}
    width={1080}
    height={1920}
    fps={30}
    durationInFrames={90}
    defaultProps={defaults}
    calculateMetadata={({props}) => ({durationInFrames: Math.max(30, (props as ExplainerProps).totalFrames)})}
  />
  <Composition id="Cover" component={CoverStill as any} width={1080} height={1920} fps={30} durationInFrames={1}
    defaultProps={defaults} />
  </>
);
