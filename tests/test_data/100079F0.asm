; ---- 100079F0 ----
?_0783:
    mov edx, dword [esp+0CH]
    sub esp, 32
    xor eax, eax
    lea ecx, [esp+2H]
    push esi
    lea esi, [esp+6H]
    sub edx, esi
    push edi
    mov esi, 15
?_0784: mov di, word [edx+ecx]
    add ecx, 2
    add di, ax
    shl edi, 1
    mov eax, edi
    dec esi
    mov word [ecx-2H], ax
    jnz ?_0784
    mov eax, dword [esp+30H]
    test eax, eax
    jl ?_0787
    mov esi, dword [esp+2CH]
    lea edi, [eax+1H]
?_0785: xor ecx, ecx
    mov cx, word [esi+2H]
    test ecx, ecx
    jz ?_0786
    mov dx, word [esp+ecx*2+8H]
    push ecx
    mov eax, edx
    and eax, 0FFFFH
    inc edx
    push eax
    mov word [esp+ecx*2+10H], dx
    call ?_0866
    add esp, 8
    mov word [esi], ax
?_0786: add esi, 4
    dec edi
    jnz ?_0785
?_0787: pop edi
    pop esi
    add esp, 32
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
