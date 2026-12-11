; ---- 1000F415 ----
?_1734:
    mov edx, dword [esi+14H]
    push edx
    call ?_2817
    add esp, 4
    test eax, eax
    jnz ?_1735
    cmp dword [esi+14H], -1
    jz ?_1735
    push 1
    push ?_5318
    push 18832
    push ?_5260
    call ?_0267
    add esp, 16
    mov eax, 2
    pop edi
    pop esi
    pop ebp
    ret
