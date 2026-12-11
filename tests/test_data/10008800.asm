; ---- 10008800 ----
?_0861:
    push ebx
    mov ebx, dword [esp+8H]
    push esi
    push edi
    xor edi, edi
    xor edx, edx
    lea eax, [ebx+8CH]
    mov ecx, 7
?_0862: xor esi, esi
    mov si, word [eax]
    add eax, 4
    add edx, esi
    dec ecx
    jnz ?_0862
    push ebp
    lea eax, [ebx+0A8H]
    mov ecx, 121
    mov esi, 128
?_0863: xor ebp, ebp
    mov bp, word [eax]
    add eax, 4
    add edi, ebp
    dec ecx
    jnz ?_0863
    cmp esi, 256
    pop ebp
    jge ?_0865
    mov eax, 256
    lea ecx, [ebx+esi*4+8CH]
    sub eax, esi
?_0864: xor esi, esi
    mov si, word [ecx]
    add ecx, 4
    add edx, esi
    dec eax
    jnz ?_0864
?_0865: shr edi, 2
    cmp edx, edi
    pop edi
    setbe al
    mov byte [ebx+1CH], al
    pop esi
    pop ebx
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
