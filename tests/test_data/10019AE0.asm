; ---- 10019AE0 ----
?_2957:
    push ecx
    mov eax, dword [esp+8H]
    lea edx, [esp+8H]
    mov ecx, dword [eax+0AH]
    lea eax, [esp]
    push ecx
    push edx
    push 0
    push eax
    call ?_2425
    mov eax, dword [esp+18H]
    add esp, 16
    test eax, eax
    jnz ?_2959
    mov eax, dword [esp]
    test eax, eax
    jz ?_2958
    mov ax, word [eax+27H]
    cmp ax, 65535
    jz ?_2958
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea ecx, [eax+eax*8]
    lea eax, [?_5632+ecx*4]
    pop ecx
    ret
?_2958: xor eax, eax
?_2959: pop ecx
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
    nop
