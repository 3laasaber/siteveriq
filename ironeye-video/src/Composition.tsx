import { Composition } from "remotion";
import { IronEyeShowcase } from "./IronEyeShowcase";

export const MyComposition = () => {
  return (
    <Composition
      id="IronEyeShowcase"
      component={IronEyeShowcase}
      durationInFrames={1260}
      fps={30}
      width={1920}
      height={1080}
      defaultProps={{}}
    />
  );
};
