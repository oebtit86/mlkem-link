/* Firmware bare-metal cho STM32F411/F405: HSI 16 MHz, USART2 PA2/PA3.
 * Tra cuu thanh ghi: ST RM0383 (F411), RM0090 (F405).
 * Khong can HAL, RTOS, heap, USB CDC hoac BSP cua Zynq. */
#include "bridge.h"
#define REG32(address) (*(volatile uint32_t *)(uintptr_t)(address))
#define RCC_CR       REG32(0x40023800U)
#define RCC_CFGR     REG32(0x40023808U)
#define RCC_AHB1ENR  REG32(0x40023830U)
#define RCC_APB1RSTR REG32(0x40023820U)
#define RCC_APB1ENR  REG32(0x40023840U)
#define GPIOA_MODER  REG32(0x40020000U)
#define GPIOA_OTYPER REG32(0x40020004U)
#define GPIOA_SPEEDR REG32(0x40020008U)
#define GPIOA_PUPDR  REG32(0x4002000CU)
#define GPIOA_AFRL   REG32(0x40020020U)
#define UART_SR     REG32(0x40004400U)
#define UART_DR     REG32(0x40004404U)
#define UART_BRR    REG32(0x40004408U)
#define UART_CR1    REG32(0x4000440CU)
#define UART_CR2    REG32(0x40004410U)
#define UART_CR3    REG32(0x40004414U)
#define TIM2_CR1    REG32(0x40000000U)
#define TIM2_EGR    REG32(0x40000014U)
#define TIM2_CNT    REG32(0x40000024U)
#define TIM2_PSC    REG32(0x40000028U)
#define TIM2_ARR    REG32(0x4000002CU)
static bridge_rx rx;
static char response[BRIDGE_RESPONSE_CAP];

static void board_init(void)
{
    /* Chuyen ve HSI truoc khi bo chia clock, khong phu thuoc thach anh board. */
    RCC_CR |= 1U;
    while (!(RCC_CR & 2U)) { }
    RCC_CFGR &= ~3U;
    while (RCC_CFGR & 12U) { }
    RCC_CFGR = 0U;
    RCC_CR &= ~((1U << 24) | (1U << 16));
    REG32(0xE000ED08U) = 0x08000000U; /* VTOR: vector tai dau Flash. */
    __asm volatile ("dsb\n\tisb" ::: "memory");
    RCC_AHB1ENR |= 1U;
    RCC_APB1ENR |= (1U << 17) | 1U;
    (void)RCC_APB1ENR;
    RCC_APB1RSTR |= (1U << 17) | 1U;
    RCC_APB1RSTR &= ~((1U << 17) | 1U);
    /* Chi sua PA2/PA3; PA13/PA14 van danh cho ST-LINK/SWD. */
    GPIOA_MODER = (GPIOA_MODER & ~0xF0U) | 0xA0U;
    GPIOA_OTYPER &= ~0xCU;
    GPIOA_SPEEDR = (GPIOA_SPEEDR & ~0xF0U) | 0x50U;
    GPIOA_PUPDR = (GPIOA_PUPDR & ~0xF0U) | 0x40U; /* RX pull-up. */
    GPIOA_AFRL = (GPIOA_AFRL & ~0xFF00U) | 0x7700U;
    UART_CR1 = 0U; UART_CR2 = 0U; UART_CR3 = 0U;
    UART_BRR = 139U; /* 16 MHz / 115200, OVER8=0; baud thuc xap xi 115108. */
    UART_CR1 = (1U << 13) | (1U << 3) | (1U << 2);
    TIM2_PSC = 15U; TIM2_ARR = 0xFFFFFFFFU;
    TIM2_EGR = 1U; TIM2_CR1 = 1U; /* TIM2 dem microsecond. */
}

static void uart_send(const char *p, size_t n)
{
    while (n--) {
        while (!(UART_SR & (1U << 7))) { }
        UART_DR = (uint8_t)*p++;
    }
    while (!(UART_SR & (1U << 6))) { }
}

int main(void)
{
    board_init();
    for (;;) {
        uint32_t sr = UART_SR;
        if (sr & ((1U << 5) | 15U)) {
            /* Doc SR roi DR de xoa co RXNE/ORE/FE/NE/PE theo reference manual. */
            unsigned char byte = (unsigned char)UART_DR;
            int done = bridge_rx_push(&rx, byte, (sr & 15U) != 0U, TIM2_CNT);
            if (done != 0) {
                if (done > 0) {
                    size_t length = bridge_handle(rx.bytes, rx.used, response, sizeof(response));
                    uart_send(response, length);
                    bridge_wipe(response, sizeof(response));
                } else {
                    static const char error[] = "{\"v\":1,\"type\":\"error\",\"code\":\"UART_FRAME\"}\n";
                    uart_send(error, sizeof(error) - 1U);
                }
                bridge_wipe(rx.bytes, rx.used); rx.used = 0;
            }
        }
    }
}
