import editorialStyle from '../editorialStyle.json';
import {PaperPhotoStage} from './PaperPhotoStage';
import {FramedImage} from '../FramedImage';
import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';

export interface ImageSceneProps {
  assetPath: string;
  durationInFrames: number;
  ken_burns_style?: string;
  named_entity?: { name: string; description: string };
  caption?: string;
  photo_treatment?: 'photo'|'archive'|'comparison';
  secondary_asset_path?: string; // Optional corner overlay image
}

// Subtle animated film-grain noise via SVG feTurbulence
const FilmGrain: React.FC<{ frame: number }> = ({ frame }) => (
  <svg
    style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', pointerEvents: 'none', opacity: 0.06 }}
    xmlns="http://www.w3.org/2000/svg"
  >
    <filter id={`grain-${frame % 4}`}>
      <feTurbulence
        type="fractalNoise"
        baseFrequency={0.65 + (frame % 4) * 0.01}
        numOctaves={3}
        stitchTiles="stitch"
      />
      <feColorMatrix type="saturate" values="0" />
    </filter>
    <rect width="100%" height="100%" filter={`url(#grain-${frame % 4})`} />
  </svg>
);

// Subtle animated light-leak flash on cut-in
const LightLeak: React.FC<{ frame: number; color?: string }> = ({ frame, color = '#F5A623' }) => {
  const opacity = interpolate(frame, [0, 3, 10], [0.25, 0.08, 0], { extrapolateRight: 'clamp' });
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        background: `radial-gradient(ellipse at 20% 10%, ${color}66 0%, transparent 60%)`,
        opacity,
        pointerEvents: 'none',
        mixBlendMode: 'screen',
      }}
    />
  );
};

// Animated corner accent lines (top-left + bottom-right)
const CornerAccents: React.FC<{ frame: number; color?: string }> = ({ frame, color = '#F5A623' }) => {
  const p = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: 'clamp' });
  const SIZE = 40;
  const THICKNESS = 2;
  return (
    <>
      {/* Top-left */}
      <div style={{ position: 'absolute', top: 20, left: 20, pointerEvents: 'none' }}>
        <div style={{ width: SIZE * p, height: THICKNESS, backgroundColor: color, opacity: 0.7 }} />
        <div style={{ width: THICKNESS, height: SIZE * p, backgroundColor: color, opacity: 0.7 }} />
      </div>
      {/* Bottom-right */}
      <div style={{ position: 'absolute', bottom: 20, right: 20, pointerEvents: 'none', display: 'flex', flexDirection: 'column', alignItems: 'flex-end' }}>
        <div style={{ width: SIZE * p, height: THICKNESS, backgroundColor: color, opacity: 0.7 }} />
        <div style={{ width: THICKNESS, height: SIZE * p, backgroundColor: color, opacity: 0.7, alignSelf: 'flex-end' }} />
      </div>
    </>
  );
};

export const ImageScene: React.FC<ImageSceneProps> = ({
  assetPath,
  durationInFrames,
  ken_burns_style = 'zoom_in_center',
  named_entity,
  caption,
  secondary_asset_path,
  photo_treatment,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const cleanSrc = assetPath.replace(/^(\.\.\/)+ /, '').replace(/^(\.\.\/)/, '');
  const cleanSecondarySrc = secondary_asset_path?.replace(/^(\.\.\/)+ /, '').replace(/^(\.\.\/)/, '');

  if (/(^|\/)editorial_/.test(cleanSrc)) {
    return <AbsoluteFill><Img src={staticFile(cleanSrc)} style={{ width: '100%', height: '100%', objectFit: 'contain' }} /></AbsoluteFill>;
  }

  if (photo_treatment==='archive' || photo_treatment==='comparison') {
    const sources=[cleanSrc,...(photo_treatment==='comparison' && cleanSecondarySrc?[cleanSecondarySrc]:[])];
    return <PaperPhotoStage sources={sources} durationInFrames={durationInFrames} caption={caption || named_entity?.name || ''} archive={photo_treatment==='archive'}/>;
  }

  // Fade in over first 6 frames
  const opacity = interpolate(frame, [0, 6], [0, 1], { extrapolateRight: 'clamp' });

  const ltStart = Math.round(0.5 * fps); // used for named entity tag fade-in

  const isMissingAsset = !cleanSrc || cleanSrc === 'assets/images/placeholder.jpg';

  // Secondary image reveal spring
  const secondaryOpacity = interpolate(frame, [fps * 0.8, fps * 1.3], [0, 1], { extrapolateRight: 'clamp' });

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: editorialStyle.paper, opacity }}>
      {/* Primary Image with Ken Burns */}
      {isMissingAsset ? (
        <AbsoluteFill
          style={{
            background: editorialStyle.paper,
          }}
        />
      ) : (
        <FramedImage src={cleanSrc} durationInFrames={durationInFrames} reverse={ken_burns_style==='zoom_out_center'}/>

      )}

      {/* Cinematic Vignette */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: 'radial-gradient(ellipse at center, transparent 35%, #101b2418 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Bottom gradient for text readability */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: '35%',
          background: 'linear-gradient(to top, #f4efe466 0%, transparent 100%)',
          pointerEvents: 'none',
        }}
      />

      {/* Film Grain */}
      <FilmGrain frame={frame} />

      {/* Light Leak on cut-in */}
      <LightLeak frame={frame} />

      {/* Corner accents */}
      <CornerAccents frame={frame} />

      {/* Secondary entity image (corner badge) */}
      {cleanSecondarySrc && (
        <div
          style={{
            position: 'absolute',
            top: 30,
            right: 30,
            width: 180,
            height: 130,
            borderRadius: 8,
            overflow: 'hidden',
            opacity: secondaryOpacity,
            border: '2px solid rgba(245,166,35,0.6)',
            boxShadow: '0 4px 20px rgba(0,0,0,0.6)',
          }}
        >
          <Img
            src={staticFile(cleanSecondarySrc)}
            style={{ width: '100%', height: '100%', objectFit: 'contain', background:'#fffdf5' }}
          />
        </div>
      )}

      {/* Caption Tag — top-left amber chip */}
      {caption && (
        <div
          style={{
            position: 'absolute',
            top: 68,
            left: 20,
            color: editorialStyle.ink,
            fontFamily: 'Barlow Condensed, Oswald, sans-serif',
            fontSize: 26,
            fontWeight: 700,
            textTransform: 'uppercase',
            letterSpacing: '1.5px',
            backgroundColor: '#fffdf5ed',
            padding: '5px 16px 5px 14px',
            borderRadius: '3px',
            boxShadow: '0 2px 12px rgba(0,0,0,0.55)',
            borderLeft: '4px solid #fff',
            opacity: interpolate(frame, [4, 14], [0, 1], { extrapolateRight: 'clamp' }),
            pointerEvents: 'none',
            zIndex: 20,
          }}
        >
          {caption}
        </div>
      )}

      {/* Named Entity Tag — top-left below caption if both present */}
      {named_entity && named_entity.name && (
        <div
          style={{
            position: 'absolute',
            top: caption ? 110 : 68,
            left: 20,
            opacity: interpolate(frame, [ltStart, ltStart + 10], [0, 1], { extrapolateRight: 'clamp' }),
            pointerEvents: 'none',
            zIndex: 20,
          }}
        >
          {/* Name strip */}
          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              gap: 2,
            }}
          >
            <div
              style={{
                backgroundColor: '#fffdf5ed',
                color: editorialStyle.numberAccent,
                fontFamily: 'Barlow Condensed, Oswald, sans-serif',
                fontSize: 22,
                fontWeight: 700,
                textTransform: 'uppercase',
                letterSpacing: '1px',
                padding: '4px 14px',
                borderLeft: '4px solid #F5A623',
                boxShadow: '0 2px 10px rgba(0,0,0,0.5)',
              }}
            >
              {named_entity.name}
            </div>
            {named_entity.description && (
              <div
                style={{
                  backgroundColor: '#f4efe4',
                  color: editorialStyle.ink,
                  fontFamily: 'Barlow Condensed, Oswald, sans-serif',
                  fontSize: 16,
                  fontWeight: 600,
                  textTransform: 'uppercase',
                  letterSpacing: '0.8px',
                  padding: '3px 14px',
                }}
              >
                {named_entity.description}
              </div>
            )}
          </div>
        </div>
      )}
    </AbsoluteFill>
  );
};
