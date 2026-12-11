; ---- 100222B5 ----
?_4593:
    push ebx
    push ebp
    push esi
    push edi
    mov edi, dword [esp+14H]
?_4594: cmp dword [?_5477], 1
    jle ?_4595
    movzx eax, byte [edi]
    push 8
    push eax
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4596
?_4595: movzx eax, byte [edi]
    mov ecx, dword [?_5475]
    mov al, byte [ecx+eax*2]
    and eax, 08H
?_4596: test eax, eax
    jz ?_4597
    inc edi
    jmp ?_4594
