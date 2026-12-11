; ---- 100222EB ----
?_4597:
    movzx esi, byte [edi]
    inc edi
    cmp esi, 45
    mov ebp, esi
    jz ?_4598
    cmp esi, 43
    jnz ?_4599
?_4598: movzx esi, byte [edi]
    inc edi
?_4599: xor ebx, ebx
?_4600: cmp dword [?_5477], 1
    jle ?_4601
    push 4
    push esi
    call ?_4068
    pop ecx
    pop ecx
    jmp ?_4602
?_4601: mov eax, dword [?_5475]
    mov al, byte [eax+esi*2]
    and eax, 04H
?_4602: test eax, eax
    jz ?_4603
    lea eax, [ebx+ebx*4]
    lea ebx, [esi+eax*2-30H]
    movzx esi, byte [edi]
    inc edi
    jmp ?_4600
