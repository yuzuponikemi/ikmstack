import {Composition} from 'remotion';
import {Dialogue} from './Dialogue';
import type {Props} from './types';

const empty: Props = {title: '', book: '', audio: '', duration: 1, sections: [], lines: [], visuals: [], sounds: [], bgm: false, charas: {}};
export const Root = () => (
  <Composition id="Dialogue" component={Dialogue} width={1920} height={1080} fps={30} durationInFrames={30}
    defaultProps={empty} calculateMetadata={({props}) => ({durationInFrames: Math.ceil(props.duration * 30)})} />
);
