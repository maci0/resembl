; ---- 1000F5D6 ----
?_1746:
    mov dl, byte [esi]
    mov edi, dword [?_5668]
    mov eax, edx
    and eax, 0FFH
    add edi, eax
    lea ecx, [eax+eax*2]
    shl ecx, 4
    add ecx, eax
    lea ecx, [ecx+ecx*2]
    mov al, byte [edi+ecx*4+247H]
    lea edi, [edi+ecx*4]
    cmp al, byte [edi+248H]
    jc ?_1747
    push ?_5324
    call ?_0263
    add esp, 4
    mov eax, 1
    pop edi
    pop esi
    ret
