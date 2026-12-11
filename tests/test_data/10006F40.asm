; ---- 10006F40 ----
?_0714:
    mov edx, dword [esp+4H]
    push esi
    mov ecx, 286
    xor esi, esi
    lea eax, [edx+8CH]
?_0715: mov word [eax], si
    add eax, 4
    dec ecx
    jnz ?_0715
    lea eax, [edx+980H]
    mov ecx, 30
?_0716: mov word [eax], si
    add eax, 4
    dec ecx
    jnz ?_0716
    lea eax, [edx+0A74H]
    mov ecx, 19
?_0717: mov word [eax], si
    add eax, 4
    dec ecx
    jnz ?_0717
    mov dword [edx+16A4H], esi
    mov dword [edx+16A0H], esi
    mov dword [edx+16A8H], esi
    mov dword [edx+1698H], esi
    mov word [edx+48CH], 1
    pop esi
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
