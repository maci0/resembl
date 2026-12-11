; ---- 10022538 ----
?_4623:
    mov esi, 32768
?_4624: test dword [ebx+8H], esi
    jnz ?_4625
    push ebx
    call ?_4618
    add dword [ebp-4H], 65535
    pop ecx
    jmp ?_4624
