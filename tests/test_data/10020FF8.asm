; ---- 10020FF8 ----
?_4354:
    push ebp
    mov ebp, esp
    sub esp, 12
    push ebx
    and dword [ebp-8H], 00H
    push esi
    push edi
    mov edi, dword [ebp+8H]
    mov bl, byte [edi]
    lea esi, [edi+1H]
    mov dword [ebp-4H], esi
?_4355: cmp dword [?_5477], 1
    jle ?_4356
    movzx eax, bl
    push 8
    push eax
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4357
?_4356: mov ecx, dword [?_5475]
    movzx eax, bl
    mov al, byte [ecx+eax*2]
    and eax, 08H
?_4357: test eax, eax
    jz ?_4358
    mov bl, byte [esi]
    inc esi
    jmp ?_4355
