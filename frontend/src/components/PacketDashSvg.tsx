'use client';

import React from 'react';

interface PacketDashSvgProps {
  isRunning?: boolean;
  bagOpen?: boolean;
  className?: string;
}

/** Packet Dash (PD), the Relay mascot. Layered vector with a rubber-hose run cycle.
 *  `isRunning` plays the run animation; `bagOpen` swaps the closed messenger bag for the open one with envelopes. */
export function PacketDashSvg({
  isRunning = true,
  bagOpen = false,
  className = 'w-28 h-28',
}: PacketDashSvgProps) {
  return (
    <svg
      viewBox="0 0 320 340"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={`overflow-visible select-none ${className}`}
      aria-label="Packet Dash Mascot"
    >
      <style>{`
        @keyframes pd-bob {
          0%, 100% { transform: translateY(0px) rotate(0deg); }
          25% { transform: translateY(-9px) rotate(2deg); }
          50% { transform: translateY(1px) rotate(-1deg); }
          75% { transform: translateY(-9px) rotate(2deg); }
        }
        @keyframes pd-ear-top {
          0%, 100% { transform: rotate(0deg); }
          30% { transform: rotate(-11deg); }
          70% { transform: rotate(6deg); }
        }
        @keyframes pd-ear-bottom {
          0%, 100% { transform: rotate(0deg); }
          35% { transform: rotate(-15deg); }
          75% { transform: rotate(8deg); }
        }
        @keyframes pd-leg-front {
          0%, 100% { transform: rotate(-28deg); }
          50% { transform: rotate(34deg); }
        }
        @keyframes pd-leg-back {
          0%, 100% { transform: rotate(34deg); }
          50% { transform: rotate(-28deg); }
        }
        @keyframes pd-arm-front {
          0%, 100% { transform: rotate(24deg); }
          50% { transform: rotate(-26deg); }
        }
        @keyframes pd-arm-back {
          0%, 100% { transform: rotate(-26deg); }
          50% { transform: rotate(24deg); }
        }
        @keyframes pd-bag-swing {
          0%, 100% { transform: rotate(0deg) translateY(0px); }
          25% { transform: rotate(-7deg) translateY(-3px); }
          50% { transform: rotate(4deg) translateY(1px); }
          75% { transform: rotate(-6deg) translateY(-2px); }
        }
        @keyframes pd-tail {
          0%, 100% { transform: rotate(0deg) scale(1); }
          50% { transform: rotate(-12deg) scale(1.06); }
        }

        .pd-running .pd-body-group {
          transform-origin: 165px 210px;
          animation: pd-bob 0.48s infinite ease-in-out;
        }
        .pd-running .pd-ear-1 {
          transform-origin: 148px 82px;
          animation: pd-ear-top 0.48s infinite ease-in-out;
        }
        .pd-running .pd-ear-2 {
          transform-origin: 135px 92px;
          animation: pd-ear-bottom 0.48s infinite ease-in-out;
        }
        .pd-running .pd-leg-r {
          transform-origin: 182px 232px;
          animation: pd-leg-front 0.48s infinite ease-in-out;
        }
        .pd-running .pd-leg-l {
          transform-origin: 148px 232px;
          animation: pd-leg-back 0.48s infinite ease-in-out;
        }
        .pd-running .pd-arm-r {
          transform-origin: 188px 168px;
          animation: pd-arm-back 0.48s infinite ease-in-out;
        }
        .pd-running .pd-arm-l {
          transform-origin: 144px 168px;
          animation: pd-arm-front 0.48s infinite ease-in-out;
        }
        .pd-running .pd-bag {
          transform-origin: 136px 205px;
          animation: pd-bag-swing 0.48s infinite ease-in-out;
        }
        .pd-running .pd-tail-group {
          transform-origin: 132px 222px;
          animation: pd-tail 0.24s infinite ease-in-out;
        }
      `}</style>

      {/* Ground Shadow */}
      <ellipse cx="162" cy="316" rx="68" ry="11" fill="rgba(0,0,0,0.16)" />

      <g className={isRunning ? 'pd-running' : ''}>
        <g className="pd-body-group">
          {/* BACK ARM (Viewer's Right) */}
          <g className="pd-arm-r">
            <path
              d="M188 168 C206 176, 216 196, 232 178"
              stroke="#000000"
              strokeWidth="15"
              strokeLinecap="round"
            />
            {/* Cuff */}
            <path
              d="M219 183 C224 189, 231 192, 236 188"
              stroke="#000000"
              strokeWidth="18"
              strokeLinecap="round"
            />
            <path
              d="M220 183 C225 189, 231 191, 235 188"
              stroke="#FFFFFF"
              strokeWidth="10"
              strokeLinecap="round"
            />
            {/* Smooth White Glove (No lines on back) */}
            <path
              d="M226 168 C224 156, 238 150, 246 157 C253 155, 259 162, 256 169 C261 175, 256 185, 247 186 C239 190, 227 184, 226 175 Z"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
              strokeLinejoin="round"
            />
          </g>

          {/* BACK LEG (Viewer's Left) */}
          <g className="pd-leg-l">
            <path
              d="M148 230 L124 282"
              stroke="#000000"
              strokeWidth="16"
              strokeLinecap="round"
            />
            {/* Sneaker */}
            <g transform="translate(82, 268)">
              {/* Midsole */}
              <path
                d="M6 28 C6 36, 56 36, 58 26 L56 20 L8 22 Z"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="4.5"
                strokeLinejoin="round"
              />
              {/* Black Upper */}
              <path
                d="M10 23 C10 10, 26 4, 42 8 L54 16 C58 20, 56 25, 48 26 L12 26 Z"
                fill="#000000"
                stroke="#000000"
                strokeWidth="4"
                strokeLinejoin="round"
              />
              {/* White Toe Cap */}
              <path
                d="M38 14 C48 13, 56 17, 56 24 L37 25 C35 20, 35 16, 38 14 Z"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="3.5"
              />
              {/* White Side Oval */}
              <ellipse
                cx="24"
                cy="20"
                rx="7"
                ry="4"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="2.5"
              />
              {/* Laces */}
              <path
                d="M27 8 L34 6 M31 12 L38 10"
                stroke="#FFFFFF"
                strokeWidth="3.5"
                strokeLinecap="round"
              />
            </g>
          </g>

          {/* FLUFFY TAIL */}
          <g className="pd-tail-group">
            <path
              d="M134 210 C122 206, 114 214, 118 223 C112 230, 118 240, 128 238 C132 243, 142 240, 142 232 Z"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
              strokeLinejoin="round"
            />
          </g>

          {/* FRONT LEG (Viewer's Right) */}
          <g className="pd-leg-r">
            <path
              d="M182 230 L200 264 L188 290"
              stroke="#000000"
              strokeWidth="16"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            {/* Sneaker */}
            <g transform="translate(172, 276)">
              {/* Midsole */}
              <path
                d="M6 28 C6 37, 60 37, 62 27 L60 20 L8 22 Z"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="4.5"
                strokeLinejoin="round"
              />
              {/* Black Upper */}
              <path
                d="M10 23 C10 10, 26 4, 44 8 L58 16 C62 20, 60 25, 50 26 L12 26 Z"
                fill="#000000"
                stroke="#000000"
                strokeWidth="4"
                strokeLinejoin="round"
              />
              {/* White Toe Cap */}
              <path
                d="M40 14 C50 13, 60 17, 60 24 L39 25 C37 20, 37 16, 40 14 Z"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="3.5"
              />
              {/* White Side Oval */}
              <ellipse
                cx="25"
                cy="20"
                rx="8"
                ry="4.5"
                fill="#FFFFFF"
                stroke="#000000"
                strokeWidth="2.5"
              />
              {/* Laces */}
              <path
                d="M28 8 L36 6 M32 12 L40 10"
                stroke="#FFFFFF"
                strokeWidth="3.5"
                strokeLinecap="round"
              />
            </g>
          </g>

          {/* TORSO & DRAWSTRING SHORTS */}
          <g>
            {/* Torso */}
            <path
              d="M144 156 L190 156 L194 206 L140 206 Z"
              fill="#000000"
            />
            {/* Shorts */}
            <path
              d="M138 204 L196 204 L208 242 L176 248 L168 234 L156 248 L128 240 Z"
              fill="#000000"
              stroke="#000000"
              strokeWidth="4"
              strokeLinejoin="round"
            />
            {/* White Waistband */}
            <path
              d="M139 206 Q168 212 195 206"
              stroke="#FFFFFF"
              strokeWidth="3.5"
              strokeLinecap="round"
            />
            {/* White Shorts Leg Hems */}
            <path
              d="M129 239 Q143 244 156 247"
              stroke="#FFFFFF"
              strokeWidth="3.5"
              strokeLinecap="round"
            />
            <path
              d="M177 247 Q193 245 207 241"
              stroke="#FFFFFF"
              strokeWidth="3.5"
              strokeLinecap="round"
            />
            {/* Drawstring Bow (No Buttons) */}
            <g transform="translate(173, 214)">
              <path
                d="M0 0 C-8 -6, -13 2, -2 3 M0 0 C8 -6, 13 2, 2 3 M-1 2 L-5 13 M1 2 L5 13"
                stroke="#FFFFFF"
                strokeWidth="3"
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            </g>
          </g>

          {/* CROSSBODY STRAP */}
          <path
            d="M190 160 C178 184, 158 204, 134 216"
            stroke="#000000"
            strokeWidth="12"
            strokeLinecap="round"
          />
          <path
            d="M190 160 C178 184, 158 204, 134 216"
            stroke="#6B7280"
            strokeWidth="6"
            strokeLinecap="round"
          />

          {/* MESSENGER BAG (Closed or Open Flap Variation, No Logo) */}
          <g className="pd-bag" transform="translate(88, 198) rotate(14)">
            {/* Bag Body */}
            <rect
              x="6"
              y="14"
              width="48"
              height="44"
              rx="10"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
            />
            {/* Side Gusset Depth */}
            <path
              d="M44 15 C52 16, 56 22, 56 30 L56 46 C56 54, 50 58, 42 58"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
            />

            {bagOpen ? (
              <>
                {/* Open Flap Raised */}
                <path
                  d="M6 16 L10 -6 C12 -12, 46 -12, 48 -6 L52 16 Z"
                  fill="#FFFFFF"
                  stroke="#000000"
                  strokeWidth="4.5"
                  strokeLinejoin="round"
                />
                {/* Envelopes Peeking Out */}
                <g transform="translate(12, 2)">
                  <rect
                    x="0"
                    y="4"
                    width="18"
                    height="13"
                    transform="rotate(-12)"
                    fill="#FFFFFF"
                    stroke="#000000"
                    strokeWidth="3"
                  />
                  <path
                    d="M0 4 L9 10 L17 2"
                    transform="rotate(-12)"
                    stroke="#000000"
                    strokeWidth="2.5"
                  />
                  <rect
                    x="14"
                    y="0"
                    width="19"
                    height="14"
                    transform="rotate(8)"
                    fill="#FFFFFF"
                    stroke="#000000"
                    strokeWidth="3"
                  />
                  <path
                    d="M14 0 L24 7 L33 1"
                    transform="rotate(8)"
                    stroke="#000000"
                    strokeWidth="2.5"
                  />
                </g>
                {/* Bag Opening Rim */}
                <path
                  d="M6 16 Q28 20 52 16"
                  stroke="#000000"
                  strokeWidth="4.5"
                />
              </>
            ) : (
              <>
                {/* Closed Flap */}
                <path
                  d="M5 18 C5 12, 51 12, 51 18 L50 32 C50 38, 6 38, 6 32 Z"
                  fill="#FFFFFF"
                  stroke="#000000"
                  strokeWidth="4.5"
                  strokeLinejoin="round"
                />
                {/* Center Strap & Buckle */}
                <rect
                  x="24"
                  y="24"
                  width="8"
                  height="24"
                  rx="3"
                  fill="#6B7280"
                  stroke="#000000"
                  strokeWidth="3.5"
                />
                <rect
                  x="22"
                  y="32"
                  width="12"
                  height="8"
                  rx="2"
                  fill="#FFFFFF"
                  stroke="#000000"
                  strokeWidth="3"
                />
              </>
            )}
          </g>

          {/* FRONT ARM & SMOOTH GLOVE (Viewer's Left) */}
          <g className="pd-arm-l">
            <path
              d="M144 168 C126 176, 120 194, 140 194"
              stroke="#000000"
              strokeWidth="15"
              strokeLinecap="round"
            />
            {/* Cuff */}
            <ellipse
              cx="141"
              cy="192"
              rx="8"
              ry="11"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
            />
            {/* Smooth White Glove (No lines on back) */}
            <path
              d="M142 181 C148 175, 162 177, 166 184 C171 187, 171 195, 166 198 C166 204, 158 207, 152 204 C145 206, 139 200, 140 192 Z"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4.5"
              strokeLinejoin="round"
            />
          </g>

          {/* HEAD & EARS */}
          <g>
            {/* Top Ear */}
            <g className="pd-ear-1">
              <path
                d="M154 84 C144 46, 122 14, 108 18 C95 22, 114 58, 144 88 Z"
                fill="#000000"
                stroke="#000000"
                strokeWidth="4"
                strokeLinejoin="round"
              />
              <path
                d="M148 78 C140 50, 125 28, 117 30 C110 33, 123 56, 143 80 Z"
                fill="#FFFFFF"
              />
            </g>

            {/* Lower Ear */}
            <g className="pd-ear-2">
              <path
                d="M140 92 C110 72, 72 56, 66 68 C60 80, 98 96, 136 98 Z"
                fill="#000000"
                stroke="#000000"
                strokeWidth="4"
                strokeLinejoin="round"
              />
              <path
                d="M132 92 C110 78, 84 68, 80 74 C76 80, 102 90, 130 94 Z"
                fill="#FFFFFF"
              />
            </g>

            {/* Head Base (Black) */}
            <circle
              cx="168"
              cy="122"
              r="44"
              fill="#000000"
              stroke="#000000"
              strokeWidth="4"
            />

            {/* White Headband */}
            <path
              d="M124 114 C136 86, 196 84, 210 108 L211 118 C194 96, 138 98, 124 124 Z"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4"
              strokeLinejoin="round"
            />

            {/* White Face Mask & Cheeks */}
            <path
              d="M135 122 C135 104, 158 100, 169 112 C178 99, 202 102, 204 120 C214 124, 215 138, 202 144 C194 158, 154 162, 142 146 C127 142, 126 128, 135 122 Z"
              fill="#FFFFFF"
              stroke="#000000"
              strokeWidth="4"
              strokeLinejoin="round"
            />

            {/* Pie-Cut Vintage Eyes */}
            <g>
              {/* Left Eye */}
              <ellipse cx="158" cy="121" rx="7.5" ry="12" fill="#000000" />
              <path d="M158 121 L165 114 L166 121 Z" fill="#FFFFFF" />
              {/* Right Eye */}
              <ellipse cx="185" cy="119" rx="7" ry="11.5" fill="#000000" />
              <path d="M185 119 L192 112 L193 119 Z" fill="#FFFFFF" />
            </g>

            {/* Nose */}
            <ellipse
              cx="186"
              cy="135"
              rx="6.5"
              ry="4"
              transform="rotate(-8 186 135)"
              fill="#000000"
            />
            <ellipse cx="184" cy="133.5" rx="2" ry="1" fill="#FFFFFF" />

            {/* Happy Open Mouth & Tongue */}
            <path
              d="M154 139 Q172 144 190 139 C188 154, 162 157, 154 139 Z"
              fill="#000000"
              stroke="#000000"
              strokeWidth="3"
              strokeLinejoin="round"
            />
            <path
              d="M161 148 Q169 143 177 149 C172 153, 164 153, 161 148 Z"
              fill="#FFFFFF"
            />
          </g>
        </g>
      </g>
    </svg>
  );
}
