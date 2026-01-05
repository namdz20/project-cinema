document.addEventListener("DOMContentLoaded", () => {

    const snowContainer = document.getElementById("snowContainer");
    const snowflakeCount = 60; // số lượng bông tuyết (tăng lên nếu muốn dày hơn)

    function createSnowflake() {
        const snowflake = document.createElement("div");
        snowflake.classList.add("snowflake");

        // Random size
        const sizes = ["small", "medium", "large", "xlarge"];
        snowflake.classList.add(sizes[Math.floor(Math.random() * sizes.length)]);

        // Random vị trí & animation
        snowflake.style.left = Math.random() * 100 + "vw";
        snowflake.style.animationDuration = (4 + Math.random() * 6) + "s";
        snowflake.style.opacity = 0.5 + Math.random() * 0.5;

        snowContainer.appendChild(snowflake);

        // Tự hủy sau khi rơi xong
        setTimeout(() => {
            snowflake.remove();
        }, 11000);
    }

    // Khởi tạo và lặp lại tạo tuyết
    for (let i = 0; i < snowflakeCount; i++) {
        setTimeout(createSnowflake, i * 150);
    }

    setInterval(createSnowflake, 300);
});
