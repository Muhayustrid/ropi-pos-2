export default {
	content: ["./index.html", "./src/**/*.{vue,js,ts,jsx,tsx}"],
	theme: {
		extend: {
			screens: {
				xs: "400px",
			},
			colors: {
				primary: {
					DEFAULT: "#0070cc",
					dark: "#005ba6",
					light: "#eaf2fb",
				},
			},
			fontFamily: {
				sans: [
					'"Plus Jakarta Sans Variable"',
					'"Plus Jakarta Sans"',
					"system-ui",
					"-apple-system",
					"sans-serif",
				],
			},
		},
	},
	plugins: [],
}
