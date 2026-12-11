; ---- 1000FB03 ----
?_1788:
    push eax
    call ?_2753
    mov eax, dword [esp+0CH]
    add esp, 4
    test eax, eax
    jz ?_1789
    mov byte [eax], 1
    mov byte [eax+1H], 0
    mov dword [eax+6H], 0
?_1789: xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
