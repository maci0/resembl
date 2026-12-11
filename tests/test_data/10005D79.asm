; ---- 10005D79 ----
?_0572:
    cmp esi, -5
    jz ?_0573
    cmp dword [ebp], 0
    jnz ?_0574
?_0573: mov dword [edi+18H], ?_5130
    mov esi, 4294967293
?_0574: mov edx, dword [edi+28H]
    push ebx
    push edx
    call near [edi+24H]
    add esp, 8
    mov eax, esi
    pop esi
    pop ebp
    pop edi
    pop ebx
    pop ecx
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
    nop
    nop
